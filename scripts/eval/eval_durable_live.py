#!/usr/bin/env python3
"""Plan, and only when told to run, the live reduced-control experiment (issue #5768).

Runs the #5425 routing corpus under two instruction-control configurations
on the Claude or Codex harness and writes `OutcomeRecord` JSONL that
`eval_durable_outcome.py` reads. See `_durable_live.py` for why this is not the
#6031 routing runner and which record fields are measured or proxies.

    eval_durable_live.py                                   # dry run, zero spend
    eval_durable_live.py --live --use-stored-login --output-dir DIR
    eval_durable_live.py --harness codex --live --use-stored-login --output-dir DIR
    eval_durable_live.py --live --use-stored-login --reviewer-model MODEL --output-dir DIR

The default is a dry run: it prints the control sizes and the launch upper
bound, and starts no process. `--live` spends, and also needs
`--use-stored-login`, the operator's acknowledgement that the run bills to the
Claude or Codex login stored on this machine. No credential file is read here.
With `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN` both exported, a Claude run
goes to that gateway instead, and the gateway decides who pays. The `transport`
block of `run-summary.json` says which one it was.

`--reviewer-model` adds an independent reviewer launch per accepted task run
(`_durable_review.py`). Without it `review_findings` is null. A live record also
carries a null `human_correction_minutes` (no human in the run, and a human cannot
time a run that has not happened), so it classifies `UNVERIFIED`. Each run's change
is saved under `changes/<control>/` in the output directory. After the run, a human
times a correction of that change and `eval_human_minutes_join.py` writes the minutes
into copies of the records. Whether to keep that clause is an open owner decision on
#5768; the minutes file format is in `_human_minutes.py`.

Exit codes (AGENTS.md): 0 every task produced a record. 1 the comparison is
WORSE or UNVERIFIED. 2 invalid arguments, corpus, or control files, or an
unusable gateway URL. 3 a harness failure left a task without a record, or the
records gave no valid report. 4 `--live` without `--use-stored-login`, or the
harness CLI is not on PATH.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from _durable_live import (
    CONTROLS,
    DEFAULT_MAX_TURNS,
    HARNESSES,
    ExperimentResult,
    InvocationBudget,
    LiveRunError,
    RunSettings,
    control_text,
    max_invocations,
    run_experiment,
)
from _durable_live_record import record_to_row
from _durable_outcome import build_report, compare
from _durable_review import REVIEWER_CONTROL_SUFFIX, ReviewerSpec, reviewer_identity
from _outcome_record import DurableOutcomeError
from _routing_scenario import RoutingCorpusError, Scenario, load_corpus, load_extension_corpus
from _run_changes import write_patch
from eval_transport import redaction
from eval_transport.gateway_check import GatewayUnusableError, base_url_problem
from eval_transport.record import reported_transport

#: One JSON object of a report.
JsonFields = dict[str, object]

EXIT_OK = 0
EXIT_UNVERIFIED_OR_WORSE = 1
EXIT_CONFIG = 2
EXIT_HARNESS_FAILURE = 3
EXIT_AUTH = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CORPUS = REPO_ROOT / "evals" / "routing-benchmark" / "scenarios"
BASELINE_CONTROL = "current"
CANDIDATE_CONTROL = "reduced"
_FAILING_RESULTS = frozenset({"WORSE", "UNVERIFIED"})
DEFAULT_MODEL = {"claude": "haiku", "codex": "gpt-5.6-luna"}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument(
        "--extension-corpus",
        type=Path,
        help="directory of post_integration_regression scenarios, run after --corpus",
    )
    parser.add_argument("--harness", choices=HARNESSES, default="claude")
    parser.add_argument(
        "--model",
        help=f"model passed to the harness (default: {DEFAULT_MODEL['claude']} for claude, "
        f"{DEFAULT_MODEL['codex']} for codex)",
    )
    parser.add_argument("--effort", default="low")
    parser.add_argument(
        "--reviewer-model",
        help="turns on the independent reviewer arm with this model, on the run's harness. "
        "Without it review_findings is null. Live records stay UNVERIFIED either way "
        "until eval_human_minutes_join.py adds a timed correction pass",
    )
    parser.add_argument(
        "--reviewer-effort",
        help="reviewer effort (default: the run's --effort)",
    )
    parser.add_argument("--max-turns", type=int, default=DEFAULT_MAX_TURNS)
    parser.add_argument("--retry-budget", type=int, default=1, help="correction rounds per task")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--first-repeat", type=int, default=0, help="index of the first repeat")
    parser.add_argument("--max-invocations", type=int, default=60, help="hard launch cap")
    parser.add_argument("--tasks", help="comma-separated scenario ids to run (default: all)")
    parser.add_argument("--controls", help="comma-separated controls to run (default: all)")
    parser.add_argument("--live", action="store_true", help="spend: launch the harness CLI")
    parser.add_argument("--use-stored-login", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    return parser


def _split(value: str | None) -> list[str] | None:
    return None if value is None else [item.strip() for item in value.split(",") if item.strip()]


def _select(scenarios: list[Scenario], tasks: str | None) -> list[Scenario]:
    wanted = _split(tasks)
    if wanted is None:
        return scenarios
    known = {s.scenario_id: s for s in scenarios}
    missing = [task for task in wanted if task not in known]
    if missing or not wanted:
        raise LiveRunError(f"--tasks names no known scenario: {missing or 'empty list'}")
    return [known[task] for task in wanted]


def _select_controls(controls: str | None) -> list[str]:
    wanted = _split(controls)
    if wanted is None:
        return list(CONTROLS)
    unknown = [name for name in wanted if name not in CONTROLS]
    if unknown or not wanted:
        raise LiveRunError(f"--controls names no known control: {unknown or 'empty list'}")
    return wanted


def _validate(args: argparse.Namespace) -> str | None:
    if args.live and args.output_dir is None:
        return "--live requires --output-dir"
    if args.output_dir is not None and not args.live:
        return "--output-dir is only valid with --live"
    for name in ("max_turns", "repeats", "max_invocations"):
        if getattr(args, name) < 1:
            return f"--{name.replace('_', '-')} must be at least 1"
    if args.reviewer_effort is not None and args.reviewer_model is None:
        return "--reviewer-effort needs --reviewer-model"
    if args.reviewer_model is not None and not args.reviewer_model.strip():
        return "--reviewer-model must not be empty"
    try:
        _reviewer_spec(args)
    except ValueError as exc:
        return str(exc)
    if args.first_repeat < 0:
        return "--first-repeat must not be negative"
    if args.retry_budget < 0:
        return "--retry-budget must not be negative"
    return None


def _reviewer_spec(args: argparse.Namespace) -> ReviewerSpec | None:
    """The reviewer arm from the flags, or `None` when `--reviewer-model` is absent."""
    if args.reviewer_model is None:
        return None
    return ReviewerSpec(args.harness, args.reviewer_model, args.reviewer_effort or args.effort)


def _git_head(repo_root: Path) -> str:
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else "unknown"


def plan_report(
    scenarios: Sequence[Scenario],
    texts: Mapping[str, str],
    args: argparse.Namespace,
) -> JsonFields:
    reviewer = _reviewer_spec(args)
    bound = max_invocations(
        len(scenarios),
        len(texts),
        args.repeats,
        args.retry_budget,
        reviewer=reviewer is not None,
    )
    return {
        "mode": "dry-run",
        "model_calls": 0,
        "harness": args.harness,
        "model": args.model or DEFAULT_MODEL[args.harness],
        "tasks": [s.scenario_id for s in scenarios],
        "controls": {
            name: {"files": list(CONTROLS[name]), "bytes": len(text.encode("utf-8"))}
            for name, text in texts.items()
        },
        "repeats": args.repeats,
        "first_repeat": args.first_repeat,
        "retry_budget": args.retry_budget,
        "reviewer": reviewer_identity(reviewer),
        "max_invocations": bound,
        "cap": args.max_invocations,
        "within_cap": bound <= args.max_invocations,
    }


def _write_json(path: Path, value: JsonFields) -> None:
    path.write_text(json.dumps(redaction.redact_gateway_values(value), indent=2), "utf-8")


def _write_jsonl(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    kept = map(redaction.redact_gateway_values, rows)
    lines = [json.dumps(row, sort_keys=True) + "\n" for row in kept]
    path.write_text("".join(lines), "utf-8")


def _analyze(result: ExperimentResult, out: Path) -> tuple[JsonFields, int]:
    """Write per-control reports and the matched comparison. Return (summary, exit code)."""
    summary: JsonFields = {}
    for control, records in result.records.items():
        _write_jsonl(out / f"{control}.jsonl", [record_to_row(r) for r in records])
        if records:
            report = build_report(records)
            _write_json(out / f"report-{control}.json", report)
            summary[f"{control}_status"] = report["status"]
    if BASELINE_CONTROL not in result.records or CANDIDATE_CONTROL not in result.records:
        summary["comparison"] = "not run: a subset run holds one control"
        return summary, EXIT_OK
    base = result.records[BASELINE_CONTROL]
    cand = result.records[CANDIDATE_CONTROL]
    try:
        comparison = compare(base, cand)
    except DurableOutcomeError as exc:
        summary["comparison"] = f"refused: {exc}"
        return summary, EXIT_HARNESS_FAILURE if result.harness_failures else EXIT_CONFIG
    _write_json(out / "comparison.json", comparison)
    summary["comparison"] = comparison["result"]
    return summary, EXIT_UNVERIFIED_OR_WORSE if comparison[
        "result"
    ] in _FAILING_RESULTS else EXIT_OK


def _codex_version() -> str:
    done = subprocess.run(
        ["codex", "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        stdin=subprocess.DEVNULL,
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def _effort_fields(args: argparse.Namespace, result: ExperimentResult) -> JsonFields:
    """Requested and observed effort. Verified only when the backend named it every time.

    `effort_verified` covers producer launches only, so a reviewer on a different
    `--reviewer-effort` cannot unverify the producers. The reviewer's observed
    effort is its own field.
    """
    if args.harness == "claude":
        return {
            "effort_verified": False,
            "effort_observed": "unobservable: the claude stream does not report effort",
        }
    producers = [i for i in result.invocations if not i.control.endswith(REVIEWER_CONTROL_SUFFIX)]
    reviewers = [i for i in result.invocations if i.control.endswith(REVIEWER_CONTROL_SUFFIX)]
    seen = sorted({e for i in producers for e in i.facts.efforts})
    every = bool(producers) and all(i.facts.efforts for i in producers)
    fields: JsonFields = {
        "effort_verified": every and seen == [args.effort],
        "effort_observed": seen or "none: no backend frame named an effort",
    }
    if reviewers:
        fields["reviewer_effort_observed"] = (
            sorted({e for i in reviewers for e in i.facts.efforts})
            or "none: no backend frame named an effort"
        )
    return fields


def _run_live(
    scenarios: Sequence[Scenario],
    texts: Mapping[str, str],
    args: argparse.Namespace,
) -> int:
    model = args.model or DEFAULT_MODEL[args.harness]
    settings = RunSettings(
        model,
        args.effort,
        args.max_turns,
        args.retry_budget,
        harness=args.harness,
        cli_version=_codex_version() if args.harness == "codex" else "",
        reviewer=_reviewer_spec(args),
    )
    budget = InvocationBudget(args.max_invocations)
    result = run_experiment(
        scenarios,
        texts,
        settings,
        budget,
        repeats=args.repeats,
        first_repeat=args.first_repeat,
    )
    out: Path = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    for (control, task_id, repeat), patch in result.patches.items():
        write_patch(out, control, task_id, repeat, redaction.redact_gateway_secrets(patch))
    _write_jsonl(out / "invocations.jsonl", [i.summary() for i in result.invocations])
    summary, code = _analyze(result, out)
    summary.update(
        {
            "harness_scope": f"{args.harness} only, not cross-harness",
            "harness": args.harness,
            "commit": _git_head(args.repo_root),
            "requested_model": model,
            "requested_effort": args.effort,
            "reviewer": reviewer_identity(settings.reviewer),
            **_effort_fields(args, result),
            "first_repeat": args.first_repeat,
            "repeats": args.repeats,
            "launches": budget.used,
            "harness_failures": [list(item) for item in result.harness_failures],
            "reviewer_failures": [list(item) for item in result.reviewer_failures],
            "change_patches": len(result.patches),
            "control_bytes": {n: len(t.encode("utf-8")) for n, t in texts.items()},
        }
    )
    if args.harness == "claude":
        summary["transport"] = reported_transport(provider="claude-cli", calls=budget.used)
    _write_json(out / "run-summary.json", summary)
    print(json.dumps(redaction.redact_gateway_values(summary), indent=2))
    failed = bool(result.harness_failures or result.reviewer_failures)
    return EXIT_HARNESS_FAILURE if failed and code == EXIT_OK else code


def _live_refusal(args: argparse.Namespace) -> tuple[str, int] | None:
    """Find what stops `--live` before the first launch: the message and the exit code."""
    if not args.use_stored_login:
        payer = f"stored {args.harness} login"
        if args.harness == "claude":
            payer += ", or the gateway when its base URL and auth token are both exported"
        return f"--live needs --use-stored-login (bills to the {payer})", EXIT_AUTH
    if shutil.which(args.harness) is None:
        return f"{args.harness} is not on PATH", EXIT_AUTH
    problem = base_url_problem(os.environ) if args.harness == "claude" else None
    return (f"live run refused, {problem}", EXIT_CONFIG) if problem else None


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    problem = _validate(args)
    if problem:
        print(f"error: {problem}", file=sys.stderr)
        return EXIT_CONFIG
    try:
        corpus = load_corpus(args.corpus)
        if args.extension_corpus is not None:
            corpus = [*corpus, *load_extension_corpus(args.extension_corpus)]
        scenarios = _select(corpus, args.tasks)
        names = _select_controls(args.controls)
        texts = {name: control_text(args.repo_root, name) for name in names}
    except (RoutingCorpusError, LiveRunError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    if not args.live:
        print(json.dumps(plan_report(scenarios, texts, args), indent=2))
        return EXIT_OK
    refusal = _live_refusal(args)
    if refusal is not None:
        message, code = refusal
        print(f"error: {message}", file=sys.stderr)
        return code
    try:
        return _run_live(scenarios, texts, args)
    except GatewayUnusableError:
        # The gateway check already printed the cause.
        return EXIT_HARNESS_FAILURE
    except (DurableOutcomeError, LiveRunError) as exc:
        # The text can name a model or a tool that the agent's stream reported.
        print(f"error: {redaction.redact_gateway_secrets(str(exc))}", file=sys.stderr)
        return EXIT_HARNESS_FAILURE


if __name__ == "__main__":
    sys.exit(main())
