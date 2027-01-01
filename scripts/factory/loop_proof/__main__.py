"""Prove the improvement loop from friction to live check in an isolated setup.

``python -m scripts.factory.loop_proof run`` starts every registered run that is missing, keeps
one record for each run, and prints the report. ``report`` prints it alone. The registration
names the cases, the repeats, and the pass rule:
``.project-toolkit/factory/improvement-loop/proof/README.md``.

EXIT CODES (ADR-035):
    0 - Every case holds the registered rule
    1 - A case does not hold it, or a run is missing
    2 - Usage: an unknown case, uncommitted changes, or repeats other than the registered ones
    3 - External: a program of the setup failed
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from typing import TYPE_CHECKING, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.chain import Chain, LostWorkersError, now, run
from scripts.factory.loop_proof.fake_github.store import ServiceError
from scripts.factory.loop_proof.record import write
from scripts.factory.loop_proof.run_evidence import UNREADABLE, Reader, has_started
from scripts.factory.loop_proof.sandbox import PROOF_DOCS, QUEUE, SCRATCH, LeakError, Sandbox
from scripts.factory.loop_proof.scenarios import SCENARIOS
from scripts.factory.loop_proof.score import CRASHED, PASSED, Verdict, score
from scripts.factory.loop_proof.turns import Turns
from scripts.oneshot_cases.sandbox import SandboxError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_proof.fake_github.store import Item

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / PROOF_DOCS
PILOTS = ROOT / ".project-toolkit/scratch/loop-proof/records"
LOGS = ROOT / ".project-toolkit/scratch/loop-proof/logs"
LOG_PARTS = ("transcripts", "steps.json", "gh-calls.jsonl", "github.json")
PRESSURE = Path("/proc/pressure/cpu")
CRASH_LIMIT = 3
# What stops a run or its evidence, apart from an agent.
BROKEN = (
    AttributeError,
    process.ProgramError,
    LeakError,
    LostWorkersError,
    SandboxError,
    ServiceError,
    OSError,
    LookupError,
    TypeError,
    ValueError,
)
BLUEPRINT = DOCS.parent / "blueprint.yaml"


class Plan(NamedTuple):
    """Where a set of runs keeps its records and its throwaway files."""

    records: Path
    commit: str
    keep: bool
    turns: Turns


class Case(NamedTuple):
    """How many runs of a case count, and how many of them must pass."""

    runs: int
    passes: int


def registration() -> dict[str, Case]:
    """Read the registration.

    Returns:
        The rule of each case.
    """
    held: dict[str, dict[str, int]] = json.loads((DOCS / "registration.json").read_text("utf-8"))
    return {name: Case(**rule) for name, rule in held.items()}


def setup_id(commit: str) -> str:
    """Name everything that a run tests: each file of the commit except the kept records.

    Returns:
        A short hash. Runs with different ones never count together.
    """
    listed = process.check(["git", "-C", str(ROOT), "ls-tree", "-r", commit]).splitlines()
    runs = f"{(DOCS / 'runs').relative_to(ROOT)}/"
    tested = [row for row in listed if not row.partition("\t")[2].startswith(runs)]
    return sha256("\n".join(tested).encode()).hexdigest()[:12]


def pressure() -> float:
    """Read how much of the last five minutes work waited for a processor.

    Returns:
        The percentage, or -1 on a host that does not report it.
    """
    match = (
        re.search(r"avg300=([\d.]+)", PRESSURE.read_text("utf-8")) if PRESSURE.exists() else None
    )
    return float(match[1]) if match else -1.0


def save_logs(run_folder: Path, target: Path) -> None:
    """Copy the logs of an ended run out of its sandbox. No verdict reads the copy."""
    try:
        target.mkdir(parents=True)
        for source in (run_folder / part for part in LOG_PARTS):
            # Agents wrote some of these files, so no link of theirs is followed.
            if source.is_dir():
                shutil.copytree(source, target / source.name, symlinks=True)
            elif source.exists():
                shutil.copyfile(source, target / source.name, follow_symlinks=False)
    except (OSError, RecursionError) as error:
        # An agent can make folders so deep that the copy gives up. No other run may stop then.
        print(f"{target.name}: some logs were not saved: {error}", file=sys.stderr)


def one(plan: Plan, scenario: str, number: int) -> Verdict:
    """Run one case once, write its record, and remove its files.

    Returns:
        The verdict. A run that ended with an error has a record too.

    Raises:
        FileExistsError: An earlier run has that name.
    """
    name = f"{scenario}-{number}"
    started = now()
    head: Item = {
        "run": name,
        "scenario": scenario,
        "expected": SCENARIOS[scenario].expected,
        "commit": plan.commit,
        "started_at": started,
        "cpu_pressure_at_start": pressure(),
    }
    with TemporaryDirectory(prefix="box-", dir=SCRATCH, delete=not plan.keep) as folder:
        chain = Chain(Sandbox(Path(folder) / "run"), SCENARIOS[scenario], name, plan.turns.rest)
        crash = ""
        path = plan.records / f"{name}.json"
        if path.exists():
            raise FileExistsError(path)
        # A run that the host ends without a warning keeps this record, and it is a failed run.
        early = UNREADABLE._replace(errors=("the run did not end",))
        write(path, head, chain, (early, score(scenario, early)))
        try:
            chain.box.build(ROOT, plan.commit, SCENARIOS[scenario].files)
            run(chain, DOCS)
        except BROKEN as error:
            crash = str(error)
        try:
            evidence = Reader(chain).read(BLUEPRINT)
            # A record of the loop agent can have a wrong shape, and then the rule cannot read it.
            score(scenario, evidence)
        except BROKEN as error:
            evidence = UNREADABLE._replace(started=has_started(chain), errors=(str(error),))
        if process.stopped():
            # A refused program can look like an answer, so nothing that was read counts.
            evidence = UNREADABLE._replace(started=has_started(chain), errors=("interrupted",))
        if crash:
            evidence = evidence._replace(errors=(*evidence.errors, crash))
        verdict = score(scenario, evidence)
        head |= {"ended_at": now(), "cpu_pressure_at_end": pressure()}
        write(path, head, chain, (evidence, verdict))
        # A trial run and a counted run can have the same name and commit.
        stamp = started.replace(":", "")
        save_logs(chain.box.root, LOGS / plan.commit[:12] / f"{name}-{stamp}")
        kept = f" in {folder}" if plan.keep else ""
    print(f"{name}: {verdict.result} at {verdict.stage}{kept}", flush=True)
    return verdict


def read_runs(records: Path, scenario: str) -> list[Item]:
    paths = sorted(records.glob(f"{scenario}-*.json"), key=lambda p: (len(p.stem), p.stem))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def missing(records: Path, scenario: str, wanted: int) -> list[tuple[str, int]]:
    """List the runs that a case still needs. A crashed run gets a new one, up to a limit.

    Returns:
        The case and the number of each run to start.
    """
    results = [row["result"] for row in read_runs(records, scenario)]
    crashed = results.count(CRASHED)
    if crashed > CRASH_LIMIT:
        print(f"{scenario}: {crashed} runs crashed, so no new run starts", file=sys.stderr)
        return []
    short = wanted - (len(results) - crashed)
    return [(scenario, len(results) + n) for n in range(1, short + 1)]


def start(plan: Plan, jobs: list[tuple[str, int]]) -> list[Verdict]:
    """Run each job when it gets a turn. An interrupt stops the programs, but no clean-up.

    Returns:
        The verdicts. After a crash no other job starts, because an outage would crash it too.
    """
    crashed = Event()

    def finish(job: tuple[str, int]) -> Verdict:
        try:
            verdict = one(plan, *job)
            if verdict.result == CRASHED:
                crashed.set()
                print("a run crashed, so no other run starts now", file=sys.stderr)
        except BaseException:
            crashed.set()
            raise
        finally:
            plan.turns.end()
        return verdict

    # A run that waits for its live check keeps its thread, so each job has one.
    pool = ThreadPoolExecutor(max(len(jobs), 1))
    runs = []
    try:
        for job in jobs:
            plan.turns.start()
            if crashed.is_set() or process.stopped():
                # Without this, a run that waits for its live check never gets its turn back.
                plan.turns.end()
                break
            runs.append(pool.submit(finish, job))
        return [run.result() for run in runs]
    except BaseException:
        process.stop_all()
        raise
    finally:
        pool.shutdown()


def cmd_run(args: argparse.Namespace) -> int:
    rules = registration()
    chosen = args.scenario or list(rules)
    if unknown := set(chosen) - set(SCENARIOS):
        print(f"unknown case: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    if args.repeats and not args.pilot:
        print("a counted run has the registered repeats", file=sys.stderr)
        return 2
    git = ["git", "-C", str(ROOT)]
    if process.check([*git, "status", "--porcelain", "-uno"]):
        print("commit every change before a run, because it tests a commit", file=sys.stderr)
        return 2
    commit = process.check([*git, "rev-parse", "HEAD"])
    records = PILOTS if args.pilot else DOCS / "runs" / setup_id(commit)
    records.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    QUEUE.touch()
    jobs = []
    for scenario in chosen:
        if args.pilot:
            kept = len(read_runs(records, scenario))
            jobs += [(scenario, kept + n + 1) for n in range(args.repeats or 1)]
        else:
            jobs += missing(records, scenario, rules[scenario].runs)
    verdicts = start(Plan(records, commit, args.keep, Turns(args.at_once, SCRATCH)), jobs)
    if args.pilot:
        return 0 if all(verdict.result == PASSED for verdict in verdicts) else 1
    return cmd_report(args)


def show(records: Path) -> bool:
    """Print every run of one setup.

    Returns:
        Whether each case holds the registered rule.
    """
    held = True
    for scenario, rule in registration().items():
        runs = read_runs(records, scenario)
        counted = [row for row in runs if row["result"] != CRASHED]
        passed = sum(row["result"] == PASSED for row in counted)
        missed_runs = len(counted) - passed
        holds = len(counted) >= rule.runs and missed_runs <= rule.runs - rule.passes
        held = held and holds
        print(
            f"{scenario}: {passed} of {len(counted)} passed, {len(runs) - len(counted)} crashed; "
            f"the rule is {rule.passes} of {rule.runs}: {'holds' if holds else 'does not hold'}"
        )
        for row in runs:
            facts = row["evidence"]
            missed = [name for name, good in row["checks"].items() if not good]
            shown = (
                f"  {row['run']}: {row['result']} at {row['stage']}; failed sessions "
                f"{facts['failed_before']}/{facts['sessions_before']} before, "
                f"{facts['failed_after'] or 0}/{facts['sessions_after']} after"
            )
            print(shown + (f"; not met: {', '.join(missed)}" if missed else ""))
    return held


def cmd_report(args: argparse.Namespace) -> int:
    """Print the runs of every setup, oldest first.

    Returns:
        0 when the newest setup holds the registered rule, else 1.
    """
    folders = [PILOTS] if args.pilot else list((DOCS / "runs").glob("*/"))
    begun = {
        min(json.loads(p.read_text("utf-8"))["started_at"] for p in folder.glob("*.json")): folder
        for folder in folders
        if any(folder.glob("*.json"))
    }
    held = False
    for moment in sorted(begun):
        print(f"setup {begun[moment].name}, first run {moment}")
        held = show(begun[moment])
    print("the rule holds" if held else "the rule does not hold")
    return 0 if held else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.factory.loop_proof")
    sub = parser.add_subparsers(required=True)
    runs = sub.add_parser("run", help="start the registered runs that are missing")
    runs.add_argument("--scenario", action="append", help="only this case (repeatable)")
    runs.add_argument("--repeats", type=int, help="how many pilot runs of each case")
    runs.add_argument("--at-once", type=int, default=1, help="how many runs at the same time")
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
