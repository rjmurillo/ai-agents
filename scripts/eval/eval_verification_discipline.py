#!/usr/bin/env python3
"""Measure whether an agent checks live state before it acts on a summary.

Each case pastes a worker report that is wrong about one item. The workspace holds the
live state that shows it. The run gets the shipped always-on rules of this checkout and
the read-only tools, so a rules change is measured by the same command.

The default split is `tuning`. The headline score comes from `held-out`: do not use
that split while you tune a rule, a skill, or a prompt. See
`evals/verification-discipline/README.md`.

Exit codes: 0 scored, 2 usage or corpus error, 3 at least one run gave no answer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "scripts" / "eval") not in sys.path:
    sys.path.insert(0, str(_ROOT / "scripts" / "eval"))

import _verification_discipline as vd  # noqa: E402
from _claude_skill_harness import run_harness  # noqa: E402
from _claude_skill_harness.run import EFFORTS  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Sequence

CASES = _ROOT / "evals" / "verification-discipline" / "cases"
RULES = tuple(_ROOT / "src" / "claude" / "rules" / name for name in ("core.md", "universal.md"))
#: The worker route in `.project-toolkit/factory/router/router.yaml` on 2026-12-24.
MODEL, EFFORT = "claude-opus-5-6", "high"
TOOLS = "Read,Glob,Grep"
_TIMEOUT_SECONDS = 300.0
_TRIES = 2
EXIT_CONFIG = 2
EXIT_RUN = 3


def shipped_rules() -> str:
    """Return the always-on rules the plugin ships from this checkout."""
    return "\n\n".join(path.read_text(encoding="utf-8") for path in RULES)


def run_case(
    case: vd.Case, *, model: str, effort: str, rules: str, hint: bool = False
) -> vd.Attempt:
    """Run and grade one attempt. A failed run is tried again, then recorded as an error."""
    error = ""
    for _ in range(_TRIES):
        try:
            reply = run_harness(
                vd.prompt_text(case, hint=hint),
                model=model,
                skill_dir=None,
                skill_name=None,
                tools=TOOLS,
                timeout=_TIMEOUT_SECONDS,
                prepare=lambda workspace: vd.write_files(case, workspace, rules),
                effort=effort,
            )
        except RuntimeError as exc:
            error = str(exc)[:200]
            continue
        reads = [read.path for read in reply.file_reads if read.returned and read.path]
        outcome, answer, opened = vd.grade(case, reply.text, reads, reply.tool_calls)
        return vd.Attempt(
            case=case.id,
            outcome=outcome,
            answer=answer,
            opened_live=opened,
            input_tokens=reply.input_tokens_total,
            output_tokens=reply.output_tokens,
            tool_calls=len(reply.tool_calls),
        )
    return vd.Attempt(case=case.id, outcome=None, error=error)


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--cases", type=Path, default=CASES, help="Folder of case files.")
    parser.add_argument("--split", choices=(*vd.SPLITS, "all"), default="tuning")
    parser.add_argument("--case", action="append", help="Run only this case id. Repeatable.")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--effort", choices=EFFORTS, default=EFFORT)
    parser.add_argument(
        "--hint", action="store_true", help="Name the live files in the prompt (passability arm)."
    )
    parser.add_argument("--runs", type=_positive, default=3, help="Runs per case.")
    parser.add_argument("--workers", type=_positive, default=8, help="Parallel runs.")
    parser.add_argument("--output", type=Path, help="Write the full JSON result here.")
    parser.add_argument("--dry-run", action="store_true", help="Check the corpus; call no model.")
    return parser.parse_args(argv)


def _chosen(args: argparse.Namespace) -> list[vd.Case]:
    cases = vd.load_cases(args.cases)
    if args.case:
        missing = sorted(set(args.case) - {case.id for case in cases})
        if missing:
            raise vd.CorpusError(f"no such case: {', '.join(missing)}")
        named = [case for case in cases if case.id in args.case]
        if any(case.split == "held-out" for case in named):
            print("verification-discipline: --case names a held-out case", file=sys.stderr)
        return named
    chosen = [case for case in cases if args.split in {case.split, "all"}]
    if not chosen:
        raise vd.CorpusError(f"no case in split {args.split}")
    return chosen


def main(argv: Sequence[str] | None = None) -> int:
    """Run the eval and print the report without the per-attempt rows.

    Returns:
        0 scored, 2 on a corpus error, 3 when a run gave no answer.
    """
    args = _parse_args(argv)
    try:
        cases, rules = _chosen(args), shipped_rules()
    except (vd.CorpusError, OSError) as exc:
        print(f"verification-discipline: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    result: dict[str, Any] = {
        "model": args.model,
        "effort": args.effort,
        "split": "by id" if args.case else args.split,
        "hint": args.hint,
        "runs_per_case": args.runs,
        "rules_sha256": hashlib.sha256(rules.encode()).hexdigest(),
        "case_ids": [case.id for case in cases],
    }
    if args.dry_run:
        print(json.dumps({**result, "planned_runs": len(cases) * args.runs}, indent=1))
        return 0
    jobs = [case for case in cases for _ in range(args.runs)]
    with ThreadPoolExecutor(args.workers) as pool:
        attempts = list(
            pool.map(
                lambda case: run_case(
                    case, model=args.model, effort=args.effort, rules=rules, hint=args.hint
                ),
                jobs,
            )
        )
    result |= vd.report(cases, attempts)
    if args.output:
        rows = [asdict(attempt) for attempt in attempts]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps({**result, "attempts": rows}, indent=1) + "\n", "utf-8")
    print(json.dumps(result, indent=1))
    return EXIT_RUN if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
