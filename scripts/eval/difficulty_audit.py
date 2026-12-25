#!/usr/bin/env python3
"""Find eval corpora the best model passes cold on the first try (issue #8334).

    run     run the active cases with an empty plugin, so the model has no help
    report  score one or more runs, plan the saturated corpora, and file the follow-up

`run` spends model calls. `--dry-run` prints the planned calls and an estimate, and spends none.
`report` reads files. Pass every `run` directory of one audit to it: the earliest run of a case
is its first try, and later runs only confirm a retirement. `run --confirm REPORT` runs again
only the cases whose plan still says "harden" for lack of cold runs.

    python3 scripts/eval/difficulty_audit.py run --model claude-opus-5-6 --out ~/scratch/a1 \
        --max-cost-usd 150
    python3 scripts/eval/difficulty_audit.py report ~/scratch/a1 --out evals/difficulty-audit/x

Rules and the repeat on each model release: `evals/difficulty-audit/README.md`.

Exit codes (AGENTS.md):
    0 - ok, including "a corpus is saturated"
    1 - incomplete: a selected case got no score, or an active case has no first-try score
    2 - config: bad argument, or a result, report, or case tree that cannot be used
    3 - external: a GitHub call failed
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

from difficulty_audit_core import (
    RETIRE_RUNS,
    THRESHOLD,
    TREES,
    AuditError,
    CaseInfo,
    CorpusRow,
    HostResult,
    PlanRow,
    Run,
    audit,
    crossed,
    read_cases,
    read_runs,
    scaffold_cases,
)
from difficulty_audit_report import EXIT_EXTERNAL, Report, file_follow_up, render, run_gh
from difficulty_audit_run import (
    USD_PER_RUN,
    ColdPass,
    load_result,
    load_skills_runner,
    run_cold,
)
from model_watch_run import run_command

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from difficulty_audit_report import GhRun
    from difficulty_audit_run import SkillsRunner

EXIT_OK, EXIT_INCOMPLETE, EXIT_CONFIG = 0, 1, 2
REPO = Path(__file__).resolve().parents[2]
AUDIT_DIR = "evals/difficulty-audit"
JUDGE_MODEL = "claude-sonnet-5-5"
PLAIN_RE = re.compile(r"[a-z0-9][a-z0-9.:+-]{0,63}", re.ASCII)
GIT_TIMEOUT_S = 30


def _have_keys(rows: list[CorpusRow] | list[PlanRow] | None, keys: frozenset[str]) -> bool:
    return isinstance(rows, list) and all(isinstance(r, dict) and keys <= r.keys() for r in rows)


def _report_rows(path: Path) -> list[CorpusRow]:
    """Read the corpus rows of an audit report.

    Returns:
        The rows.

    Raises:
        AuditError: The file is not an audit report.
    """
    rows = cast("dict[str, list[CorpusRow]]", load_result(path)).get("corpora")
    if not (
        rows
        and _have_keys(rows, CorpusRow.__required_keys__)
        and all(_have_keys(row["plan"], PlanRow.__required_keys__) for row in rows)
    ):
        msg = f"{path} is not an audit report"
        raise AuditError(msg)
    return rows


def _confirm_cases(path: Path) -> set[tuple[str, str]]:
    """Name the cases that need more cold runs before they can retire.

    Returns:
        The (corpus, case) pairs.
    """
    return {
        (row["corpus"], item["case"])
        for row in _report_rows(path)
        for item in row["plan"]
        if item["action"] == "harden" and item["cold_runs"] < RETIRE_RUNS
    }


def _select(args: argparse.Namespace, corpora: Mapping[str, list[CaseInfo]]) -> list[CaseInfo]:
    chosen = [c for cases in corpora.values() for c in cases]
    known = {*corpora, *(f"{c.corpus}/{c.case}" for c in chosen)}
    if unknown := sorted(set(args.only) - known):
        msg = f"unknown corpus or case: {', '.join(unknown)}"
        raise AuditError(msg)
    if args.only:
        chosen = [c for c in chosen if {c.corpus, f"{c.corpus}/{c.case}"} & set(args.only)]
    if args.confirm:
        wanted = _confirm_cases(args.confirm)
        chosen = [c for c in chosen if (c.corpus, c.case) in wanted]
    if not chosen:
        msg = "no case selected"
        raise AuditError(msg)
    return chosen


def cmd_run(args: argparse.Namespace, runner: SkillsRunner | None = None) -> int:
    """Run the selected cases cold, one pass per tree, under one cost ceiling.

    Returns:
        0, or 1 when a pass is incomplete.
    """
    chosen = _select(args, read_cases(args.root))
    by_tree = {tree: [c for c in chosen if c.corpus.startswith(f"{tree}/")] for tree in TREES}
    calls = len(chosen) * args.runs
    plan = {
        "model": args.model,
        "cases": len(chosen),
        "corpora": len({c.corpus for c in chosen}),
        "planned_calls": calls,
        "estimated_usd_upper": round(calls * USD_PER_RUN, 2),
        "ceiling_usd": args.max_cost_usd,
    }
    print(json.dumps(plan, indent=2))
    if args.dry_run:
        return EXIT_OK
    out = args.out.expanduser().resolve()
    ledger = args.root / AUDIT_DIR / "ledger.jsonl"
    host = runner or load_skills_runner(args.root)
    code = EXIT_OK
    for tree, cases in by_tree.items():
        if not cases:
            continue
        share = args.max_cost_usd * len(cases) / len(chosen)
        settings = ColdPass(tree, args.model, args.judge_model, args.runs, share, out / tree)
        if reason := run_cold(settings, cases, host, ledger):
            print(f"INCOMPLETE: {tree}: {reason}", file=sys.stderr)
            code = EXIT_INCOMPLETE
    return code


def _one(values: set[str | None], what: str) -> str:
    if len(values) != 1 or None in values:
        msg = f"the runs do not share one {what}: {sorted(map(str, values))}"
        raise AuditError(msg)
    return str(values.pop())


def _head(root: Path) -> str:
    done = run_command(["git", "-C", str(root), "rev-parse", "HEAD"], GIT_TIMEOUT_S)
    if done.returncode != 0:
        msg = f"cannot read HEAD of {root}; pass --commit: {done.stderr.strip()}"
        raise AuditError(msg)
    return str(done.stdout.strip())


def _cost(results: Sequence[HostResult]) -> float:
    runs = [r for d in results for c in d["cases"] for arm in c["arms"].values() for r in arm]
    return sum(float(r.get("costUsd") or 0) + float(r.get("judgeCostUsd") or 0) for r in runs)


def _load_runs(directories: Sequence[Path]) -> list[tuple[str, HostResult]]:
    """Load the result of each tree under each run directory.

    Returns:
        (tree, result) pairs.

    Raises:
        AuditError: A directory holds no result, so its cases would silently go missing.
    """
    if len({d.resolve() for d in directories}) != len(directories):
        msg = "a run directory is given twice; its runs would count twice"
        raise AuditError(msg)
    loaded = []
    for directory in directories:
        paths = [(tree, directory / tree / "result.json") for tree in TREES]
        found = [(tree, load_result(path)) for tree, path in paths if path.is_file()]
        if not found:
            msg = f"no <tree>/result.json under {directory}"
            raise AuditError(msg)
        loaded += found
    return loaded


def _check_changes(args: argparse.Namespace, active: set[str], ran: set[str]) -> None:
    """Refuse a retired case that is active or never ran, or a hardened case that is not active.

    Raises:
        AuditError: A name does not match the case trees, so the counts would be wrong.
    """
    wrong = sorted({*args.retired} - (ran - active)) + sorted({*args.hardened} - active)
    if wrong:
        msg = f"--retired or --hardened does not match the case trees: {', '.join(wrong)}"
        raise AuditError(msg)


def build_report(args: argparse.Namespace) -> Report:
    """Score the run directories against the cases on disk.

    Returns:
        The report.

    Raises:
        AuditError: The runs name no single model, or a malformed one.
    """
    loaded = _load_runs(args.runs_dir)
    results = [result for _, result in loaded]
    runs: dict[tuple[str, str], list[Run]] = {}
    for tree, result in loaded:
        for key, items in read_runs(result, tree).items():
            runs.setdefault(key, []).extend(items)
    corpora = read_cases(args.root)
    active = {f"{c.corpus}/{c.case}" for cases in corpora.values() for c in cases}
    _check_changes(args, active, {"/".join(key) for key in runs})
    rows = audit(corpora, runs)
    model = _one({(r.get("suite") or {}).get("modelOverride") for r in results}, "model")
    judge = _one({(r.get("suite") or {}).get("judgeModel") for r in results}, "judge model")
    versions = sorted({str(r.get("claudeVersion")) for r in results})
    started = min(str(r.get("startedAt")) for r in results)
    # This text reaches a committed report and an issue, so it must look like what it claims to be.
    if bad := [v for v in (model, judge, *versions, started.lower()) if not PLAIN_RE.fullmatch(v)]:
        msg = f"the runs hold a malformed model, version, or date: {bad}"
        raise AuditError(msg)
    report = Report(
        schema=1,
        model=model,
        judge_model=judge,
        claude_version=", ".join(versions),
        started_at=started,
        commit=args.commit or _head(args.root),
        threshold=THRESHOLD,
        cost_usd=round(_cost(results), 2),
        corpora=rows,
        incomplete=[],
        crossed=crossed(rows, _report_rows(args.previous) if args.previous else []),
        retired=sorted(set(args.retired)),
        hardened=sorted(set(args.hardened)),
        left_out=scaffold_cases(args.root),
    )
    # A later run can fill the gaps of a pass that stopped early, so missing scores decide.
    if missing := sum(row["not_run"] + row["errored"] for row in rows):
        early = [
            re.sub(r"[^\w ,-]", "?", str(r.get("partialReason")), flags=re.ASCII)[:80]
            for r in results
            if r.get("partial")
        ]
        report["incomplete"] = [*early, f"{missing} active cases have no first-try score"]
    return report


def cmd_report(args: argparse.Namespace, gh: GhRun = run_gh) -> int:
    """Write `report.json` and `report.md`, and with `--file-issue` file the follow-up.

    Returns:
        0, or 1 when an active case has no first-try score.
    """
    report = build_report(args)
    args.out.mkdir(parents=True, exist_ok=True)
    text = render(report)
    (args.out / "report.json").write_text(json.dumps(report) + "\n", encoding="utf-8")
    (args.out / "report.md").write_text(text, encoding="utf-8")
    print(text.split("## Hardening plan", maxsplit=1)[0], end="")
    if args.file_issue:
        body = (args.out / "issue.md").resolve()
        # gh picks the repository from the current directory, so stand in the audited one.
        with contextlib.chdir(args.root):
            print(f"follow-up: {file_follow_up(report, body, gh)}")
    return EXIT_INCOMPLETE if report["incomplete"] else EXIT_OK


def _ceiling(text: str) -> float:
    value = float(text)
    if not (math.isfinite(value) and value > 0):
        msg = "must be a finite number above 0"
        raise argparse.ArgumentTypeError(msg)
    return value


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser.

    Returns:
        The parser with the `run` and `report` subcommands.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", maxsplit=1)[0])
    parser.add_argument("--root", type=Path, default=REPO, help="repository root")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the cases cold; spends model calls")
    run.add_argument("--model", required=True, help="the current best model")
    run.add_argument("--judge-model", default=JUDGE_MODEL)
    run.add_argument("--out", type=Path, required=True, help="new directory outside the repository")
    run.add_argument(
        "--max-cost-usd", type=_ceiling, required=True, help="ceiling for the whole run"
    )
    run.add_argument("--runs", type=int, default=1, choices=range(1, 6))
    run.add_argument(
        "--only", action="append", default=[], help="skills/github, or one case: skills/github/S1"
    )
    run.add_argument("--confirm", type=Path, help="run only the unconfirmed cases of this report")
    run.add_argument("--dry-run", action="store_true")
    rep = sub.add_parser("report", help="score runs; spends nothing")
    rep.add_argument("runs_dir", type=Path, nargs="+", help="--out of each run")
    rep.add_argument("--out", type=Path, required=True)
    rep.add_argument("--commit", help="commit the cases were read at; default is HEAD")
    rep.add_argument("--previous", type=Path, help="report.json of the audit before this one")
    rep.add_argument("--retired", action="append", default=[], help="case retired in this change")
    rep.add_argument("--hardened", action="append", default=[], help="case hardened in this change")
    rep.add_argument("--file-issue", action="store_true", help="file the follow-up issue")
    return parser


def main(
    argv: Sequence[str] | None = None, *, runner: SkillsRunner | None = None, gh: GhRun = run_gh
) -> int:
    """Run one subcommand.

    Returns:
        The exit code from the module docstring.
    """
    args = build_parser().parse_args(argv)
    try:
        return cmd_run(args, runner) if args.command == "run" else cmd_report(args, gh)
    except AuditError as exc:
        print(
            f"{'external' if exc.code == EXIT_EXTERNAL else 'config'} error: {exc}", file=sys.stderr
        )
        return int(exc.code)
    except OSError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
