"""Prove the improvement loop from friction to live check in an isolated setup.

``python -m scripts.factory.loop_proof run`` runs every registered case and keeps one record
for each run. ``report`` prints the results. The registration names the cases, the repeats,
and the pass rule: ``.project-toolkit/factory/improvement-loop/proof/README.md``.

EXIT CODES (ADR-035):
    0 - Every case holds the registered rule
    1 - A case does not hold it, or a run is missing
    2 - Usage: an unknown case, or uncommitted changes before a counted run
    3 - External: a program of the setup failed
"""

from __future__ import annotations

import argparse
import json
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.chain import Chain, now, run
from scripts.factory.loop_proof.evidence import UNREADABLE, Reader
from scripts.factory.loop_proof.fake_github.store import ServiceError
from scripts.factory.loop_proof.record import write
from scripts.factory.loop_proof.sandbox import PROOF_DOCS, Sandbox
from scripts.factory.loop_proof.scenarios import SCENARIOS
from scripts.factory.loop_proof.score import CRASHED, PASSED, Verdict, score

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_proof.fake_github.store import Item

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / PROOF_DOCS
SCRATCH = ROOT / ".project-toolkit/scratch/loop-proof"
BLUEPRINT = DOCS.parent / "blueprint.yaml"


class Plan(NamedTuple):
    """Where a set of runs keeps its records and its throwaway files."""

    records: Path
    commit: str
    keep: bool


def registration() -> dict[str, int]:
    """Read the registration.

    Returns:
        The repeats of each case.
    """
    held: dict[str, dict[str, int]] = json.loads((DOCS / "registration.json").read_text("utf-8"))
    return held["repeats"]


def one(plan: Plan, scenario: str, number: int) -> Verdict:
    """Run one case once, write its record, and remove its files.

    Returns:
        The verdict. A harness error counts as a crash and has a record too.
    """
    name = f"{scenario}-{number}"
    started = now()
    with TemporaryDirectory(prefix=f"{name}-", dir=SCRATCH, delete=not plan.keep) as folder:
        box = Sandbox(Path(folder) / "run")
        chain = Chain(box, SCENARIOS[scenario], name)
        box.build(ROOT, plan.commit, SCENARIOS[scenario].files)
        crash = ""
        try:
            run(chain, DOCS)
        except (process.ProgramError, OSError) as error:
            crash = str(error)
        try:
            evidence = Reader(chain).read(BLUEPRINT)
        except (process.ProgramError, ServiceError, OSError, LookupError, ValueError) as error:
            evidence = UNREADABLE._replace(errors=(str(error),))
        if crash:
            evidence = evidence._replace(errors=(*evidence.errors, crash))
        verdict = score(scenario, evidence)
        head: Item = {
            "run": name,
            "scenario": scenario,
            "expected": SCENARIOS[scenario].expected,
            "commit": plan.commit,
            "started_at": started,
            "ended_at": now(),
        }
        write(plan.records / f"{name}.json", head, chain, (evidence, verdict))
    print(f"{name}: {verdict.result} at {verdict.stage}", flush=True)
    return verdict


def next_number(records: Path, scenario: str) -> int:
    taken = [int(path.stem.rpartition("-")[2]) for path in records.glob(f"{scenario}-*.json")]
    return max(taken, default=0) + 1


def cmd_run(args: argparse.Namespace) -> int:
    repeats = registration()
    chosen = args.scenario or list(repeats)
    if unknown := set(chosen) - set(SCENARIOS):
        print(f"unknown case: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    git = ["git", "-C", str(ROOT)]
    if not args.pilot and process.check([*git, "status", "--porcelain", "-uno"]):
        print("commit the harness and the registration before a counted run", file=sys.stderr)
        return 2
    records = SCRATCH / "records" if args.pilot else DOCS / "runs"
    records.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    jobs = []
    for scenario in chosen:
        first = next_number(records, scenario)
        jobs += [(scenario, first + n) for n in range(args.repeats or repeats[scenario])]
    plan = Plan(records, process.check([*git, "rev-parse", "HEAD"]), args.keep)
    with ThreadPoolExecutor(args.at_once) as pool:
        verdicts = list(pool.map(lambda job: one(plan, *job), jobs))
    return 0 if all(verdict.result == PASSED for verdict in verdicts) else 1


def cmd_report(args: argparse.Namespace) -> int:
    """Print every kept run.

    Returns:
        0 when each case holds the registered rule, else 1.
    """
    records = SCRATCH / "records" if args.pilot else DOCS / "runs"
    held = True
    for scenario, repeats in registration().items():
        paths = sorted(records.glob(f"{scenario}-*.json"), key=lambda p: (len(p.stem), p.stem))
        runs = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
        counted = [row for row in runs if row["result"] != CRASHED]
        passed = sum(row["result"] == PASSED for row in counted)
        holds = len(counted) >= repeats and passed == len(counted)
        held = held and holds
        print(f"{scenario}: {passed} of {len(counted)} passed, {len(runs) - len(counted)} crashed")
        for row in runs:
            facts = row["evidence"]
            missed = [name for name, good in row["checks"].items() if not good]
            shown = (
                f"  {row['run']}: {row['result']} at {row['stage']}; failed sessions "
                f"{facts['failed_before']}/{facts['sessions_before']} before, "
                f"{facts['failed_after'] or 0}/{facts['sessions_after']} after"
            )
            print(shown + (f"; not met: {', '.join(missed)}" if missed else ""))
    print("the rule holds" if held else "the rule does not hold")
    return 0 if held else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.factory.loop_proof")
    sub = parser.add_subparsers(required=True)
    runs = sub.add_parser("run", help="run the registered cases")
    runs.add_argument("--scenario", action="append", help="only this case (repeatable)")
    runs.add_argument("--repeats", type=int, help="instead of the registered repeats")
    runs.add_argument("--at-once", type=int, default=2, help="how many runs at the same time")
    runs.add_argument("--pilot", action="store_true", help="keep the records in scratch only")
    runs.add_argument("--keep", action="store_true", help="keep the throwaway files")
    runs.set_defaults(action=cmd_run)
    report = sub.add_parser("report", help="print the results of every kept run")
    report.add_argument("--pilot", action="store_true")
    report.set_defaults(action=cmd_report)
    args = parser.parse_args(argv)
    # A stopped proof must still remove its files.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        return int(args.action(args))
    except process.ProgramError as error:
        print(error, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
