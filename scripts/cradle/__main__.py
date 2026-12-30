"""Run worker copies in the Cradle, and check and grade their records.

Usage:
    python -m scripts.cradle validate RECORD [RECORD ...]
    python -m scripts.cradle run SCENARIO [--model M] [--effort E] [--budget USD]
        [--timeout SECONDS] [--max-requests N] [--arm NAME] [--setting NAME=VALUE ...]
        [--attempt N] [--out FILE] [--venv DIR]
    python -m scripts.cradle grade RECORD [RECORD ...] [--venv DIR]
    python -m scripts.cradle fidelity RECORD [RECORD ...] [--store DIR]
    python -m scripts.cradle compare-arms RECORD [RECORD ...] [--venv DIR]
    python -m scripts.cradle check-scenario SCENARIO [--venv DIR]

Exit codes: 0 done and good, 1 a record is invalid, a run did not complete, a
diff was rejected or not graded, the behavior is not shown to be the same, a
comparison is not complete, or a scenario lists a wrong test, 2 bad input or a
host that cannot do the work.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.cradle.arms import check_comparable, compare_arms, grade_runs
from scripts.cradle.fidelity import SAME, fidelity
from scripts.cradle.grade import grade_record, scenario_tests
from scripts.cradle.record import REPO_ROOT, RecordError, dump, load
from scripts.cradle.run import (
    MAX_BUDGET_USD,
    MAX_REQUESTS,
    TIMEOUT_SECONDS,
    Subject,
    run_scenario,
)
from scripts.cradle.sandbox import CradleError
from scripts.cradle.scenario import NAME, find_scenario
from scripts.cradle.settings import EXAMPLE, RANGES, parse_settings
from scripts.cradle.tree import held_interrupt
from scripts.eval.actionability_io import atomic_write_text
from scripts.forge.schema import ForgeError
from scripts.forge.store import DEFAULT_STORE, Forge
from scripts.oneshot_cases.sandbox import SandboxError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from scripts.cradle.grade import Grade
    from scripts.cradle.record import Record

SCRATCH = REPO_ROOT / ".project-toolkit/scratch/cradle"


def _validate(args: argparse.Namespace) -> int:
    code = 0
    for path in args.records:
        try:
            load(path)
        except RecordError as exc:
            print(exc, file=sys.stderr)
            code = max(code, 1)
        except OSError as exc:
            print(exc, file=sys.stderr)
            code = 2
        else:
            print(f"valid: {path}")
    return code


def _write_raw(record: Record, path: Path) -> None:
    atomic_write_text(path, json.dumps(record))


def _write_private(write: Callable[[Path], None], name: str) -> Path:
    """Write to a new folder that only this user can open. No other run can take that path.

    Returns:
        The path. The shared temp folder itself would let another user plant a link there.
    """
    place = Path(tempfile.mkdtemp(prefix="cradle-")) / name
    write(place)
    return place


def _write_new(write: Callable[[Path], None], place: Path) -> Path:
    """Write beside a path, then link the whole file to it. An older record stays whole.

    A link never replaces a file, so two runs cannot take the same path.

    Returns:
        That path.

    Raises:
        RecordError: The record breaks the format.
    """
    place.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".cradle-", dir=place.parent, ignore_cleanup_errors=True
    ) as folder:
        whole = Path(folder) / "record"
        try:
            write(whole)
        except RecordError as exc:
            raise RecordError(place, exc.found) from exc
        place.hardlink_to(whole)
    return place


def _first_that_works(attempts: Sequence[Callable[[], Path]]) -> Path:
    """Make each attempt in turn until one keeps the record.

    Returns:
        Where the record is.

    Raises:
        CradleError: No place takes it.
    """
    for attempt in attempts:
        try:
            return attempt()
        except OSError as exc:
            print(f"cannot keep the record: {exc}", file=sys.stderr)
    message = "no place takes the record"
    raise CradleError(message)


def _keep(record: Record, out: Path | None) -> Path:
    """Write a record. The run is paid for, so one that breaks the format is kept too.

    Returns:
        Where the record is.

    Raises:
        RecordError: The record breaks the format.
    """
    named = [*([out] if out else []), SCRATCH / f"{record['run_id']}.json"]

    def attempts(write: Callable[[Path], None], suffix: str) -> list[Callable[[], Path]]:
        paths = [path.with_suffix(suffix) if suffix else path for path in named]
        last = partial(_write_private, write, f"record{suffix or '.json'}")
        return [*(partial(_write_new, write, path) for path in paths), last]

    try:
        return _first_that_works(attempts(partial(dump, record), ""))
    except RecordError:
        kept = _first_that_works(attempts(partial(_write_raw, record), ".invalid.json"))
        print(f"the invalid record is in {kept}", file=sys.stderr)
        raise


def _run(args: argparse.Namespace) -> int:
    if args.out and args.out.exists(follow_symlinks=False):
        message = f"--out {args.out} exists, and a run never replaces a record"
        raise CradleError(message)
    subject = Subject(
        args.model,
        args.effort,
        args.arm,
        args.attempt,
        parse_settings(args.setting),
        max_budget_usd=args.budget,
        max_requests=args.max_requests,
        timeout=args.timeout,
    )
    scenario = find_scenario(args.scenario)
    with held_interrupt() as stop:
        record = run_scenario(scenario, subject, args.venv, REPO_ROOT, stop)
        out = _keep(record, args.out)
    usage = record["usage"]
    print(f"{record['status']}: {len(record['actions'])} actions, {usage['cost_usd']} USD, {out}")
    if record["status_detail"]:
        print(record["status_detail"], file=sys.stderr)
    return int(record["status"] != "completed")


def _open(path: Path) -> Record:
    try:
        return load(path)
    except OSError as exc:
        message = f"the record does not open: {exc}"
        raise CradleError(message) from exc


def _fidelity(args: argparse.Namespace) -> int:
    verdict = fidelity([_open(path) for path in args.records], Forge(args.store))
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return int(verdict["verdict"] != SAME)


def _grade(args: argparse.Namespace) -> int:
    failed = False
    for path in args.records:
        record = _open(path)
        grade = grade_record(record, find_scenario(record["scenario_id"]), args.venv)
        verdict = {True: "accepted", False: "rejected", None: "not graded"}[grade.accepted]
        print(f"{verdict}: {path}: {grade.reason}")
        if len(grade.issues) > 1:
            for issue, passed in grade.issues.items():
                print(f"  #{issue}: {'accepted' if passed else 'rejected'}")
        failed = failed or not grade.accepted
    return int(failed)


def _compare_arms(args: argparse.Namespace) -> int:
    records = [_open(path) for path in args.records]
    check_comparable(records)
    if not (args.venv / "bin/python").exists():
        message = f"--venv {args.venv} has no bin/python to run the tests with"
        raise CradleError(message)

    def grader(record: Record) -> Grade:
        print(f"grading {record['run_id']}", file=sys.stderr)
        return grade_record(record, find_scenario(record["scenario_id"]), args.venv)

    report = compare_arms(grade_runs(records, grader))
    print(json.dumps(report, indent=2))
    return int(not report["complete"])


def _check_scenario(args: argparse.Namespace) -> int:
    scenario = find_scenario(args.scenario, draft=True)
    found = scenario_tests(scenario, args.venv)
    for name, before in found.items():
        print(f"{'listed' if name in scenario.tests else 'not listed'}: {name} ({before})")
    wrong = sorted(set(scenario.tests) - set(found))
    for name in wrong:
        print(f"the fix does not turn this test green: {name}", file=sys.stderr)
    return int(bool(wrong))


def _name(text: str) -> str:
    if not NAME.fullmatch(text):
        message = f"{text!r} does not match {NAME.pattern}"
        raise argparse.ArgumentTypeError(message)
    return text


def _count(text: str) -> int:
    if not text.isascii() or not text.isdigit() or int(text) < 1:
        message = f"{text!r} is not a whole number from 1"
        raise argparse.ArgumentTypeError(message)
    return int(text)


def _amount(text: str) -> float:
    amount = float(text)
    if not math.isfinite(amount) or amount <= 0:
        message = f"{text!r} is not an amount above 0"
        raise argparse.ArgumentTypeError(message)
    return amount


def _absolute(text: str) -> Path:
    """The sandbox mounts this path, and it has another working folder.

    Returns:
        The path from the root, with its symlinks as they are.
    """
    return Path(text).absolute()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m scripts.cradle")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("validate", help="check records against the format")
    check.add_argument("records", nargs="+", type=Path)
    check.set_defaults(act=_validate)
    run = commands.add_parser("run", help="run a worker copy; this spends model tokens")
    run.add_argument("scenario")
    run.add_argument("--model", default="claude-opus-5-6")
    run.add_argument("--effort", default="high")
    run.add_argument("--arm", type=_name, default="baseline")
    run.add_argument(
        "--setting",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help=f"a compaction setting, such as {EXAMPLE}. Names: {', '.join(RANGES)}",
    )
    run.add_argument("--attempt", type=_count, default=1)
    run.add_argument("--budget", type=_amount, default=MAX_BUDGET_USD, help="limit in USD")
    run.add_argument("--timeout", type=_amount, default=TIMEOUT_SECONDS, help="limit in seconds")
    run.add_argument(
        "--max-requests", type=_count, default=MAX_REQUESTS, help="limit of model calls"
    )
    run.add_argument("--out", type=Path)
    run.set_defaults(act=_run)
    grade = commands.add_parser("grade", help="run the tests of the real fix on a record")
    grade.add_argument("records", nargs="+", type=Path)
    grade.set_defaults(act=_grade)
    behavior = commands.add_parser("fidelity", help="compare records with the Forge's baseline")
    behavior.add_argument("records", nargs="+", type=Path, help="runs of one arm, as one group")
    behavior.add_argument("--store", type=Path, default=DEFAULT_STORE)
    behavior.set_defaults(act=_fidelity)
    arms = commands.add_parser("compare-arms", help="what an accepted result costs in each arm")
    arms.add_argument("records", nargs="+", type=Path, help="all runs of all arms")
    arms.set_defaults(act=_compare_arms)
    lists = commands.add_parser("check-scenario", help="find the tests a scenario may list")
    lists.add_argument("scenario")
    lists.set_defaults(act=_check_scenario)
    for command in (run, grade, arms, lists):
        command.add_argument("--venv", type=_absolute, default=REPO_ROOT / ".venv")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return int(args.act(args))
    except RecordError as exc:
        print(exc, file=sys.stderr)
        return 1
    except ForgeError as exc:
        print(exc, file=sys.stderr)
        return exc.exit_code
    except (CradleError, SandboxError) as exc:
        print(exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"the host cannot do this: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
