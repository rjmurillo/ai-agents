"""After the runs: confirm served models, judge deliverables, build scored rows.

Subcommands, each over one run folder written by `wv_run.py`:

  confirm-models  Join runs to a provider-log export by session id. A run that
                  another model served or a run error corroborated by failed
                  requests voids the attempt. Missing Codex evidence stays pending
                  unless the operator passes `--finalize-missing`. The export maps
                  session IDs to models and optional tokens, errors, and efforts.
  judge           Judge eligible deliverables with no result or a stored fault.
                  Frozen Codex attempts wait for provider confirmation.
  rows            Write `runs.jsonl`: one compact row per attempt, with the
                  acceptance result. A scored attempt with no `judge.json`
                  gets the fault `not judged: no judge.json`, and the command
                  exits 1 after it writes the file.
  calibrate       Judge each fixture's reference deliverable (it must pass
                  every rubric item) and another fixture's reference for the
                  same track (it must fail at least one). It runs before the
                  freeze and shows that each rubric can tell a good answer
                  from a wrong one.
  spread          Resample the runs of one arm in a `runs.jsonl` and print how
                  far a same-arm ratio moves by chance. With `--band LO HI`
                  it also simulates the A/A control and prints the share of
                  draws in which every track ties. It sets the A/A band from
                  pilot runs before the freeze.

Usage:

    uv run --frozen python -m evals.workflow_value.wv_pipeline confirm-models --runs <dir> --served <file>
    uv run --frozen python -m evals.workflow_value.wv_pipeline judge --runs <dir> [--workers 4]
    uv run --frozen python -m evals.workflow_value.wv_pipeline rows --runs <dir> --out <runs.jsonl>
    uv run --frozen python -m evals.workflow_value.wv_pipeline calibrate --runs <dir>
    uv run --frozen python -m evals.workflow_value.wv_pipeline spread --rows <runs.jsonl> --size 15

Exit codes: 0 ok, 1 a `judge.json` on disk still has a fault, a run became void, or
`rows` found a scored attempt that was never judged, 2 bad arguments, a protocol
with no valid band for `spread`, or missing provider settings. `calibrate` exits
with 1 when the rubric reads a case wrongly; its code is in `wv_calibrate.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import (
    wv_arms,
    wv_calibrate,
    wv_fixture,
    wv_freeze,
    wv_judge,
    wv_pipeline_models,
    wv_pipeline_rows,
    wv_pipeline_spread,
)
from .forge import proc
from .wv_pipeline_spread import spread_main
from .wv_records import has_fault, load_records, row_protocol_problems, stored_judge, write_json
from .wv_types import HarnessError

if TYPE_CHECKING:
    from collections.abc import Callable

    from .wv_types import Doc

HERE = Path(__file__).resolve().parent

JUDGE_TIMEOUT = 300
# Pause before judge retry N (after N failed calls): BASE * 2^(N-1), capped, then cut by
# jitter to between half and all of that, so parallel workers do not retry in step.
JUDGE_BACKOFF_BASE = 2.0
JUDGE_BACKOFF_CAP = 30.0
STDERR_TAIL = 300

NOT_JUDGED = wv_pipeline_rows.NOT_JUDGED
Served = wv_pipeline_models.Served
confirm_models = wv_pipeline_models.confirm_models
build_row = wv_pipeline_rows.build_row
build_rows = wv_pipeline_rows.build_rows
write_rows = wv_pipeline_rows.write_rows
rows_command = wv_pipeline_rows.rows_command
SPREAD_QUANTILES = wv_pipeline_spread.SPREAD_QUANTILES
Resample = wv_pipeline_spread.Resample
spread_report = wv_pipeline_spread.spread_report
candidate_bands = wv_pipeline_spread.candidate_bands


def judge_env(home: Path) -> dict[str, str]:
    """Return the isolated environment of one judge call.

    Returns:
        The environment variables for the judge process.
    """
    endpoint, key = wv_arms.provider()
    config = home / "claude-config"
    config.mkdir(parents=True, exist_ok=True)
    return {
        "HOME": str(home),
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "TERM": "dumb",
        "CLAUDE_CONFIG_DIR": str(config),
        "ANTHROPIC_BASE_URL": endpoint,
        "ANTHROPIC_AUTH_TOKEN": key,
    }


JITTER = random.SystemRandom()  # unpredictable jitter keeps parallel judges from retrying together


def backoff_seconds(failed_calls: int, rand: Callable[[], float] = JITTER.random) -> float:
    """Return the pause before the retry that follows `failed_calls` failed judge calls.

    Returns:
        Seconds in [cap/2, cap] of the doubled base, never above JUDGE_BACKOFF_CAP.
    """
    ceiling = min(JUDGE_BACKOFF_CAP, JUDGE_BACKOFF_BASE * 2 ** max(failed_calls - 1, 0))
    return float(ceiling * (0.5 + 0.5 * rand()))


def _failure(attempt: int, fault: str, done: proc.CommandResult, secret: str) -> Doc:
    """Describe one failed judge call for `judge.json`.

    Returns:
        The attempt number, a cause code, the exit code, and the last STDERR_TAIL characters
        of stderr with the provider key removed.
    """
    stderr = done.stderr.replace(secret, wv_judge.REDACTED) if secret else done.stderr
    return {
        "attempt": attempt,
        "cause": wv_judge.cause_code(fault, timed_out=proc.timed_out(done)),
        "exit_code": done.returncode,
        "stderr_tail": stderr[-STDERR_TAIL:],
    }


class Backoff(NamedTuple):
    """How the judge waits between failed calls: the sleep, and the random draw of the jitter."""

    sleep: Callable[[float], None] = time.sleep
    rand: Callable[[], float] = JITTER.random


REAL_BACKOFF = Backoff()


def judge_one(
    folder: Path, record: Doc, tasks: Doc, cfg: Doc, backoff: Backoff = REAL_BACKOFF
) -> Doc:
    """Judge one attempt and write `judge.json`.

    `fault` keeps the last fault text, as before. `failures` lists every failed call, and
    `exhausted` is true when no call gave a usable reply. `backoff` lets a test
    run the wait without real time.

    Returns:
        The judge result that was written.
    """
    track = tasks["tracks"][record["track"]]
    fixture = wv_fixture.load(record["fixture"])
    ids = [item["id"] for item in track["rubric"]]
    deliverable = record["observation"].get("deliverable") or ""
    result: Doc = {"items": None, "fault": wv_judge.NO_DELIVERABLE, "attempts": 0, "notes": ""}
    if deliverable.strip():
        diff = wv_judge.unified_diff(
            wv_fixture.tree(fixture, "plan"), wv_fixture.tree(fixture, "review")
        )
        prompt = wv_judge.build_prompt(track, fixture, deliverable, diff)
        argv = wv_judge.judge_argv(cfg["judge"]["model"], cfg["judge"]["effort"])
        max_attempts = int(cfg["judge"]["max_attempts"])
        failures: list[Doc] = []
        for attempt in range(1, max_attempts + 1):
            with tempfile.TemporaryDirectory(prefix="wv-judge-") as tmp:
                env = judge_env(Path(tmp))
                done = proc.run(argv, Path(tmp), env, limit=JUDGE_TIMEOUT, stdin_text=prompt)
                items, fault = wv_judge.read_judge_output(done.stdout, cfg["judge"]["model"], ids)
                notes = wv_judge.reply_notes(done.stdout)
                if proc.timed_out(done):
                    items, fault, notes = None, "judge call timed out", ""
            result = {"items": items, "fault": fault, "attempts": attempt, "notes": notes}
            if items is None:
                failures.append(_failure(attempt, fault, done, env["ANTHROPIC_AUTH_TOKEN"]))
            if items is not None:
                break
            if attempt < max_attempts:
                backoff.sleep(backoff_seconds(attempt, backoff.rand))
        if failures:
            result["failures"] = failures
            result["exhausted"] = result["items"] is None
    write_json(folder / "judge.json", result)
    return result


def run_judge(runs: Path, tasks: Doc, cfg: Doc, workers: int) -> int:
    """Judge eligible attempts with no result or a stored fault.

    Returns:
        The count of scored attempts that still lack a successful result.
    """
    todo = []
    for folder, record in load_records(runs):
        models = (record.get("facts") or {}).get("served_models")
        if cfg.get("status") == "frozen" and wv_pipeline_models.needs_provider_confirmation(
            record, models
        ):
            continue
        stored = stored_judge(folder)
        if not record.get("void") and (stored is None or has_fault(stored)):
            todo.append((folder, record))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda pair: judge_one(pair[0], pair[1], tasks, cfg), todo))
    faults = sum(
        1
        for folder, record in load_records(runs)
        if not record.get("void") and has_fault(stored_judge(folder) or {})
    )
    print(f"judged {len(results)} attempts, {faults} judge faults")
    return faults


calibration_cases = wv_calibrate.calibration_cases


def calibrate(runs: Path, tasks: Doc, cfg: Doc, workers: int) -> list[str]:
    """Judge the calibration cases with `judge_one`. The cases live in `wv_calibrate.py`.

    Returns:
        One message for each case the rubric read wrongly.
    """
    return wv_calibrate.calibrate(runs, tasks, cfg, workers, judge_one)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    spread = sub.add_parser("spread")
    spread.add_argument("--rows", type=Path, required=True)
    spread.add_argument("--arm", default="base")
    spread.add_argument("--acceptance", choices=("gated", "judged"), required=True)
    spread.add_argument("--size", type=int, required=True, help="runs per arm per track")
    spread.add_argument("--draws", type=int, default=20000)
    spread.add_argument("--seed", type=int, default=20261215)
    spread.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    spread.add_argument(
        "--band", type=float, nargs=2, action="append", metavar=("LO", "HI"),
        help="a candidate band; repeat it to compare several",
    )  # fmt: skip
    for name in ("confirm-models", "judge", "rows", "calibrate"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--runs", type=Path, required=True)
        cmd.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    sub.choices["confirm-models"].add_argument("--served", type=Path, required=True)
    sub.choices["confirm-models"].add_argument("--finalize-missing", action="store_true")
    sub.choices["judge"].add_argument("--workers", type=int, default=4)
    sub.choices["calibrate"].add_argument("--workers", type=int, default=4)
    sub.choices["rows"].add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "spread":
        return spread_main(args)
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    cfg, protocol_sha256 = wv_freeze.read_protocol(args.protocol)
    if args.cmd != "calibrate":
        records = [record for _, record in load_records(args.runs)]
        problems = row_protocol_problems("attempts", records, protocol_sha256, cfg)
        if problems:
            print(f"error: {problems[0]}", file=sys.stderr)
            return 2
    if args.cmd == "confirm-models":
        served = json.loads(args.served.read_text(encoding="utf-8"))
        changed = confirm_models(args.runs, served, finalize_missing=args.finalize_missing)
        print(f"{len(changed)} attempts became void")
        return 1 if changed else 0
    if args.cmd in {"judge", "calibrate"}:
        try:
            wv_arms.provider()
        except HarnessError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.cmd == "judge":
        result = int(bool(run_judge(args.runs, tasks, cfg, args.workers)))
    elif args.cmd == "calibrate":
        wrong = calibrate(args.runs, tasks, cfg, args.workers)
        print("\n".join(wrong))
        result = int(bool(wrong))
    else:
        result = rows_command(args.runs, tasks, args.out)
    return result


if __name__ == "__main__":
    sys.exit(main())
