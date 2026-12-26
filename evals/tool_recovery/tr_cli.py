"""Command line of the tool recovery eval: prove, run, admit, report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from ..workflow_value import wv_arms
from ..workflow_value.wv_types import HarnessError
from . import tr_cases, tr_report, tr_run

if TYPE_CHECKING:
    from ..workflow_value.wv_types import Doc

REPO = Path(__file__).resolve().parents[2]


def options(argv: list[str]) -> argparse.Namespace:
    """Read the command line.

    Returns:
        The parsed options.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prove", "run", "admit", "report"):
        part = sub.add_parser(name)
        part.add_argument("--split", choices=("dev", "held-out", "all"))
        part.add_argument("--case", action="append", default=[])
        part.add_argument("--cases", type=Path, default=tr_cases.FOLDER)
    run = sub.choices["run"]
    frozen = tr_cases.settings()["settings"]
    for name in ("run", "admit", "report"):
        sub.choices[name].add_argument("--out", type=Path, required=True)
    run.add_argument(
        "--ceiling-usd",
        type=float,
        help="optional guard for a transport that bills an API key (default: no limit)",
    )
    run.add_argument("--reps", type=int, default=1)
    run.add_argument("--workers", type=int, default=6)
    run.add_argument("--model", default=frozen["model"])
    run.add_argument("--effort", default=frozen["effort"])
    run.add_argument("--arm", default=frozen["arm"], choices=("base", "toolkit"))
    run.add_argument("--toolkit-ref", default="HEAD")
    return parser.parse_args(argv)


def chosen(args: argparse.Namespace) -> list[tr_cases.Case]:
    """Return the cases of a command.

    A run takes the dev split unless the caller asks for another one, so an agent change that is
    tuned with `run` does not see a held-out case.

    Returns:
        The cases.

    Raises:
        HarnessError: When a named case does not exist or no case is left.
    """
    cases = tr_cases.load(args.cases)
    strange = sorted(set(args.case) - {case.id for case in cases})
    split = args.split or ("dev" if args.command == "run" and not args.case else "all")
    left = [c for c in tr_cases.pick(cases, split) if not args.case or c.id in args.case]
    if strange or not left:
        msg = f"unknown case: {strange}" if strange else f"no case in {args.cases} ({split})"
        raise HarnessError(msg)
    return left


def run(args: argparse.Namespace, cases: list[tr_cases.Case]) -> int:
    """Run the cases.

    Returns:
        0 when each case has its runs, 1 when a run is void or did not start.
    """
    frozen = tr_cases.settings()
    limits, out = frozen["settings"], args.out.resolve()
    cache = out.parent / "cache"
    wv_arms.provider()
    wv_arms.check_hidden([REPO, out, cache])
    assets = wv_arms.build_assets(REPO, args.toolkit_ref, cache, with_lean=False)
    setup = tr_run.Setup(
        out, assets, args.model, args.effort, args.arm, limits["run_seconds"],
        limits["max_run_usd"], frozen["allowed_repeats"],
    )  # fmt: skip
    wanted = [(case, rep) for rep in range(1, args.reps + 1) for case in cases]
    stopped = tr_run.drive(setup, wanted, args.ceiling_usd, args.workers)
    found = tr_report.read(out)
    lacks = [case.id for case in cases if len(found[case.id]) < args.reps]
    for line in filter(None, (stopped, lacks and f"runs are missing or void: {lacks}")):
        print(line, file=sys.stderr)
    return int(bool(stopped or lacks))


def summary(args: argparse.Namespace, cases: list[tr_cases.Case]) -> Doc:
    """Build the output of `admit` or `report`.

    Returns:
        A verdict for each case, or a score for each split.
    """
    found = tr_report.read(args.out)
    if args.command == "admit":
        rule = tr_cases.settings()["admission"]
        need = rule["reps"], rule["min_hard_runs"]
        return {case.id: tr_report.verdict(found[case.id], *need) for case in cases}
    splits = ("held-out", "dev")
    voids = tr_report.read(args.out, void=True)
    return {split: tr_report.score(tr_cases.pick(cases, split), found, voids) for split in splits}


def command(args: argparse.Namespace, cases: list[tr_cases.Case]) -> int:
    """Carry out the command of `args` on some cases.

    Returns:
        0 when done, 1 when a case is not sound or the run is not complete.
    """
    if args.command in {"admit", "report"}:
        print(json.dumps(summary(args, cases), indent=1))
        return 0
    notes = [f"{case.id}: {note}" for case in cases for note in tr_run.prove(case)]
    print("\n".join(notes) or f"{len(cases)} cases are sound", flush=True)
    if notes or args.command == "prove":
        return int(bool(notes))
    return run(args, cases)


def main(argv: list[str]) -> int:
    """Run one command.

    Returns:
        0 when done, 1 when a case is not sound or the run is not complete, 2 on bad input.
    """
    args = options(argv)
    try:
        return command(args, chosen(args))
    except HarnessError as exc:
        print(exc.message, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
