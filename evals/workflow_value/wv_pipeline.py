"""After the runs: confirm served models, judge deliverables, build scored rows.

Subcommands, each over one run folder written by `wv_run.py`:

  confirm-models  Join runs to a provider-log export by session id. A run that
                  another model served, or a Codex run with no log row, becomes
                  void in its `record.json`, so `wv_run.py run` reruns it. The
                  log's token total is stored beside the CLI's own count. The
                  export is a JSON object: session id to the list of
                  model ids that served it, or to an object with `models` and
                  the session's `tokens` total.
  judge           Call the blind judge once for each scored attempt that has a
                  deliverable and no `judge.json` yet.
  rows            Write `runs.jsonl`: one compact row per attempt, with the
                  acceptance result.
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

    uv run --frozen python evals/workflow_value/wv_pipeline.py confirm-models --runs <dir> --served <file>
    uv run --frozen python evals/workflow_value/wv_pipeline.py judge --runs <dir> [--workers 4]
    uv run --frozen python evals/workflow_value/wv_pipeline.py rows --runs <dir> --out <runs.jsonl>
    uv run --frozen python evals/workflow_value/wv_pipeline.py calibrate --runs <dir>
    uv run --frozen python evals/workflow_value/wv_pipeline.py spread --rows <runs.jsonl> --size 15

Exit codes: 0 ok, 1 a judge call still has a fault or a run became void,
2 bad arguments or missing provider settings.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wv_arms, wv_fixture, wv_judge, wv_score
from .forge import proc
from .wv_types import HarnessError

if TYPE_CHECKING:
    from .wv_types import Doc, Json

HERE = Path(__file__).resolve().parent

JUDGE_TIMEOUT = 300


def load_records(runs: Path) -> list[tuple[Path, Doc]]:
    """Return (folder, record) for every attempt under `runs`, by folder name.

    Returns:
        One pair per `record.json` that holds a JSON object.
    """
    found = []
    for path in sorted(runs.glob("*/record.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            found.append((path.parent, data))
    return found


def _served(entry: Json) -> tuple[list[str], int | None]:
    """Read one export entry: a list of model ids, or `{"models": [...], "tokens": N}`.

    Returns:
        The model ids and the log's token total, or None when it has none.
    """
    if isinstance(entry, dict):
        tokens = entry.get("tokens")
        return list(entry.get("models") or []), tokens if isinstance(tokens, int) else None
    return (list(entry), None) if isinstance(entry, list) else ([], None)


def confirm_models(runs: Path, served: Doc) -> list[str]:
    """Join attempts to the provider log by session id. Return the run ids that became void.

    A Codex attempt is void when the log shows another model or has no row for
    it: the Codex stream names no model, so the log is its only proof. A timed
    out Codex attempt with no row stays as it is, because it is already not
    accepted. A
    Claude Code attempt is void when the log shows another model. The log's
    token total for the session is stored as `provider_tokens`, an independent
    count beside the CLI's own.

    Returns:
        The run ids that became void in this call.
    """
    changed = []
    for folder, record in load_records(runs):
        if record.get("void"):
            continue
        models, tokens = _served(served.get(record["facts"].get("session") or ""))
        record["provider_tokens"] = tokens
        wanted = [record["requested_model"]]
        reason = None
        if models and models != wanted:
            reason = f"foreign model: {models}"
        elif record.get("harness") == "codex":
            record["facts"]["served_models"] = models
            if not models and not record.get("timed_out"):
                reason = "served model not confirmed by the provider log"
        if reason:
            record["void"] = reason
            changed.append(record["run_id"])
        (folder / "record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return changed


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


def judge_one(folder: Path, record: Doc, tasks: Doc, cfg: Doc) -> Doc:
    """Judge one attempt and write `judge.json`.

    Returns:
        The judge result that was written.
    """
    track = tasks["tracks"][record["track"]]
    fixture = wv_fixture.load(record["fixture"])
    ids = [item["id"] for item in track["rubric"]]
    deliverable = record["observation"].get("deliverable") or ""
    result: Doc = {"items": None, "fault": "no deliverable", "attempts": 0, "notes": ""}
    if deliverable.strip():
        diff = wv_judge.unified_diff(
            wv_fixture.tree(fixture, "plan"), wv_fixture.tree(fixture, "review")
        )
        prompt = wv_judge.build_prompt(track, fixture, deliverable, diff)
        argv = wv_judge.judge_argv(cfg["judge"]["model"], cfg["judge"]["effort"])
        for attempt in range(1, int(cfg["judge"]["max_attempts"]) + 1):
            with tempfile.TemporaryDirectory(prefix="wv-judge-") as tmp:
                done = proc.run(
                    argv, Path(tmp), judge_env(Path(tmp)), limit=JUDGE_TIMEOUT, stdin_text=prompt
                )
                items, fault = wv_judge.read_judge_output(done.stdout, cfg["judge"]["model"], ids)
                notes = wv_judge.reply_notes(done.stdout)
                if proc.timed_out(done):
                    items, fault, notes = None, "judge call timed out", ""
            result = {"items": items, "fault": fault, "attempts": attempt, "notes": notes}
            if items is not None:
                break
    (folder / "judge.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def run_judge(runs: Path, tasks: Doc, cfg: Doc, workers: int) -> int:
    """Judge every attempt that needs it.

    Returns:
        The count of attempts whose judge call still has a fault.
    """
    todo = [
        (folder, record)
        for folder, record in load_records(runs)
        if not record.get("void") and not (folder / "judge.json").is_file()
    ]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda pair: judge_one(pair[0], pair[1], tasks, cfg), todo))
    faults = sum(1 for r in results if r["items"] is None and r["fault"] != "no deliverable")
    print(f"judged {len(results)} attempts, {faults} judge faults")
    return faults


def build_row(folder: Path, record: Doc, tasks: Doc) -> Doc:
    """Return the compact scored row of one attempt.

    Returns:
        The row, ready for `runs.jsonl`.
    """
    track = tasks["tracks"][record["track"]]
    ids = [item["id"] for item in track["rubric"]]
    judge_path = folder / "judge.json"
    judged = json.loads(judge_path.read_text(encoding="utf-8")) if judge_path.is_file() else {}
    items = judged.get("items")
    passed, rework = wv_score.score_run(record["checks"], items, ids)
    facts, obs = record["facts"], record["observation"]
    clean = (
        not record.get("void") and not record.get("timed_out") and not record.get("isolation_hit")
    )
    return {
        "run_id": record["run_id"],
        "harness": record["harness"],
        "arm": record["arm"],
        "fixture": record["fixture"],
        "track": record["track"],
        "rep": record["rep"],
        "attempt": record["attempt"],
        "void": record.get("void"),
        "timed_out": record.get("timed_out", False),
        "isolation_hit": record.get("isolation_hit", False),
        "requested_model": record["requested_model"],
        "served_models": facts.get("served_models") or [],
        "session": facts.get("session"),
        "cli_version": facts.get("cli_version"),
        "started_skills": facts.get("started_skills") or [],
        "skill_calls": [
            {"skill": c["skill"], "ok": c["ok"]} for c in facts.get("skill_calls") or []
        ],
        "skill_reads": facts.get("skill_reads") or [],
        "references": facts.get("references") or [],
        "agent_calls": len(facts.get("agent_calls") or []),
        "tokens": facts.get("tokens"),
        "provider_tokens": record.get("provider_tokens"),
        "threads": facts.get("threads", 1),
        "child_skill_reads": facts.get("child_skill_reads") or [],
        "token_parts": facts.get("token_parts") or {},
        "cost_usd": facts.get("cost_usd"),
        "elapsed_s": record.get("elapsed_s"),
        "turns": facts.get("turns"),
        "tool_calls": facts.get("tool_calls"),
        "checks": record["checks"],
        "judge": items,
        "judge_fault": judged.get("fault") or None,
        "accepted": bool(passed and clean),
        "rework_items": rework,
        "forge_writes": len(obs.get("writes") or []),
        "unsupported_calls": len(obs.get("unsupported_calls") or []),
    }


def write_rows(runs: Path, tasks: Doc, out: Path) -> int:
    """Write `runs.jsonl` for every attempt that has a harness.

    Returns:
        The number of rows written.
    """
    rows = [
        build_row(folder, record, tasks)
        for folder, record in load_records(runs)
        if "harness" in record
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8"
    )
    print(f"wrote {len(rows)} rows to {out}")
    return len(rows)


def _calibration_case(name: str, track: str, kind: str, reference: Json) -> Doc:
    return {
        "run_id": f"{name}-{track}-{kind}",
        "fixture": name,
        "track": track,
        "kind": kind,
        "observation": {"deliverable": wv_fixture.text(reference)},
    }


def calibration_cases(tasks: Doc, fixtures: list[str]) -> list[Doc]:
    """Return one record per (fixture, track, kind) for the rubric calibration.

    Kind `ref` holds the fixture's own reference deliverable. Kind `swap`
    holds the reference of the next fixture in the list: the right format with
    the wrong content.

    Returns:
        The calibration records, ready for `judge_one`.
    """
    loaded = {name: wv_fixture.load(name) for name in fixtures}
    return [
        _calibration_case(name, track, kind, loaded[source]["reference"][spec["deliverable"]])
        for index, name in enumerate(fixtures)
        for track, spec in tasks["tracks"].items()
        for kind, source in (("ref", name), ("swap", fixtures[(index + 1) % len(fixtures)]))
    ]


def calibrate(runs: Path, tasks: Doc, cfg: Doc, workers: int) -> list[str]:
    """Judge the calibration cases.

    Returns:
        One message for each case the rubric read wrongly.
    """
    fixtures = [*tasks["pilot_fixtures"], *tasks["scored_fixtures"]]
    cases = calibration_cases(tasks, fixtures)

    def one(case: Doc) -> tuple[Doc, Doc]:
        folder = runs / case["run_id"]
        folder.mkdir(parents=True, exist_ok=True)
        done = folder / "judge.json"
        if done.is_file():
            return case, json.loads(done.read_text(encoding="utf-8"))
        return case, judge_one(folder, case, tasks, cfg)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(one, cases))
    wrong = []
    for case, result in results:
        items = result["items"]
        if items is None:
            wrong.append(f"{case['run_id']}: judge fault: {result.get('fault')}")
        elif case["kind"] == "ref" and not all(items.values()):
            failed = sorted(k for k, ok in items.items() if not ok)
            wrong.append(f"{case['run_id']}: reference fails {failed}")
        elif case["kind"] == "swap" and all(items.values()):
            wrong.append(f"{case['run_id']}: a wrong deliverable passes every item")
    print(f"calibrated {len(results)} cases, {len(wrong)} read wrongly")
    return wrong


SPREAD_QUANTILES = (0.0025, 0.025, 0.5, 0.975, 0.9975)


class Resample(NamedTuple):
    """How to resample: runs per group, number of draws, and the random seed."""

    size: int
    draws: int
    seed: int


def spread_report(
    rows: list[Doc],
    arm: str,
    sample: Resample,
    bands: list[tuple[float, float]] | None = None,
) -> Doc:
    """Return the same-arm ratio quantiles, and the A/A pass share for each band.

    Returns:
        Harness to cells of quantiles and band results.
    """
    size, draws, seed = sample
    report: Doc = {}
    scored = [r for r in wv_score.scored_runs(rows) if r["arm"] == arm and not r.get("void")]
    for harness in sorted({r["harness"] for r in scored}):
        pool = [r for r in scored if r["harness"] == harness]
        cells: Doc = wv_score.aa_spread(pool, size, draws, seed)
        for cell in cells.values():
            ratios = cell.pop("ratios")
            cell["quantiles"] = {str(q): wv_score.quantile(ratios, q) for q in SPREAD_QUANTILES}
        for lo, hi in bands or []:
            held = wv_score.aa_hold(pool, size, draws, seed, wv_score.Band(lo, hi))
            cells[f"band {lo} {hi}"] = {
                "aa_passes": held["all_tie"] / draws,
                "tie_share_by_track": {
                    track: counts[wv_score.TIES] / draws for track, counts in held["tracks"].items()
                },
            }
        report[harness] = cells
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    spread = sub.add_parser("spread")
    spread.add_argument("--rows", type=Path, required=True)
    spread.add_argument("--arm", default="base")
    spread.add_argument("--size", type=int, required=True, help="runs per arm per track")
    spread.add_argument("--draws", type=int, default=20000)
    spread.add_argument("--seed", type=int, default=20261215)
    spread.add_argument(
        "--band", type=float, nargs=2, action="append", metavar=("LO", "HI"),
        help="a candidate band; repeat it to compare several",
    )  # fmt: skip
    for name in ("confirm-models", "judge", "rows", "calibrate"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--runs", type=Path, required=True)
        cmd.add_argument("--protocol", type=Path, default=HERE / "protocol.json")
    sub.choices["confirm-models"].add_argument("--served", type=Path, required=True)
    sub.choices["judge"].add_argument("--workers", type=int, default=4)
    sub.choices["calibrate"].add_argument("--workers", type=int, default=4)
    sub.choices["rows"].add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "spread":
        lines = args.rows.read_text(encoding="utf-8").splitlines()
        rows = [json.loads(line) for line in lines if line.strip()]
        bands = [(lo, hi) for lo, hi in args.band or []]
        sample = Resample(args.size, args.draws, args.seed)
        report = spread_report(rows, args.arm, sample, bands)
        print(json.dumps(report, indent=1, sort_keys=True))
        return 0
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    cfg = json.loads(args.protocol.read_text(encoding="utf-8"))
    if args.cmd == "confirm-models":
        served = json.loads(args.served.read_text(encoding="utf-8"))
        changed = confirm_models(args.runs, served)
        print(f"{len(changed)} attempts became void")
        return 1 if changed else 0
    if args.cmd in {"judge", "calibrate"}:
        try:
            wv_arms.provider()
        except HarnessError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    if args.cmd == "judge":
        return 1 if run_judge(args.runs, tasks, cfg, args.workers) else 0
    if args.cmd == "calibrate":
        wrong = calibrate(args.runs, tasks, cfg, args.workers)
        print("\n".join(wrong))
        return 1 if wrong else 0
    write_rows(args.runs, tasks, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
