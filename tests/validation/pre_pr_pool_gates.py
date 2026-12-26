"""Gate table for the ``test_pre_pr_pool*.py`` files.

A ``pre_pr_pool`` worker imports its gate table by module name, so the gates a
test hands to a real pool must live in an importable module, not in the test
function. Each entry has the one attribute the worker reads: ``run``.

A gate that waits to be killed reads its PID directory from the test arguments.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

from scripts.validation.evidence import CheckOutcome
from scripts.validation.subprocess_runner import run_subprocess

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

CHILD_LINE = "line from a child process"
# How a caller in another process learns the directory to put in ``args.pid_dir``.
PID_DIR_ENV = "PRE_PR_POOL_TEST_PID_DIR"
# The child of ``_waits_with_a_child``: it records its own pid, then waits.
_CHILD_THAT_WAITS = (
    "import os, sys, time, pathlib; "
    "pathlib.Path(sys.argv[1], f'{os.getpid()}.child').write_text(''); "
    "time.sleep(120)"
)
FAILED_DETAIL = "two findings"
# What ``_complains_then_dies`` writes to standard error before it dies.
LAST_WORDS = "diagnostic before the death"
SLEEP_SECONDS = 0.3
# What ``adopt`` received in this process. Empty in the test process.
ADOPTED: list[str] = []


class GateSignalError(Exception):
    """Stands in for a control-flow exception the runner matches by class."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.gate_message = message


class UnpicklableError(Exception):
    """An exception that cannot cross a process boundary: its state holds a lambda."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.callback = lambda: None


def _passes(repo_root: Path, _args: argparse.Namespace) -> bool:
    print(f"[OK] scanned {repo_root.name}")
    return True


def _fails_with_outcome(_repo_root: Path, _args: argparse.Namespace) -> CheckOutcome:
    print("docs/probe.md:3 finding")
    return CheckOutcome.failed(
        "Outcome Gate", reason="legacy.boolean_contract", detail=FAILED_DETAIL
    )


def _raises(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("before the raise")
    message = "the validator raised"
    raise GateSignalError(message)


def _exits(_repo_root: Path, _args: argparse.Namespace) -> bool:
    raise SystemExit(3)


def _dies(_repo_root: Path, _args: argparse.Namespace) -> bool:
    os._exit(9)


def _complains_then_dies(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print(LAST_WORDS, file=sys.stderr, flush=True)
    os._exit(9)


def _prints_from_a_child(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("line from the gate")
    pid = os.posix_spawn(
        sys.executable, [sys.executable, "-c", f"print({CHILD_LINE!r})"], os.environ
    )
    return os.waitpid(pid, 0)[1] == 0


def _returns_an_unpicklable_value(
    _repo_root: Path, _args: argparse.Namespace
) -> Callable[[], bool]:
    return lambda: True


def _raises_an_unpicklable_error(_repo_root: Path, _args: argparse.Namespace) -> bool:
    message = "cannot cross"
    raise UnpicklableError(message)


def _reads_marker_policy(_repo_root: Path, args: argparse.Namespace) -> bool:
    return all(
        os.environ.get(key) == args.marker_policy
        for key in (
            "REVIEW_MARKER_ENFORCED",
            "CI",
            "GITHUB_ACTIONS",
            "STRICT_CANONICAL_CHECK",
            "GH_REPO",
        )
    )


def _reads_quick(_repo_root: Path, args: argparse.Namespace) -> bool:
    return bool(args.quick)


def _writes_to_stderr(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("note on stderr", file=sys.stderr)
    return True


def _writes_to_both_streams(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("line on stdout")
    print("line on stderr", file=sys.stderr)
    return True


def _waits_to_be_killed(_repo_root: Path, args: argparse.Namespace) -> bool:
    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    if getattr(args, "diagnostic", False):
        print("x" * 70000 + "stalled diagnostic", file=sys.stderr, flush=True)
    time.sleep(120)
    return True


def _wait_on_a_child(pid_dir: str) -> None:
    run_subprocess([sys.executable, "-c", _CHILD_THAT_WAITS, pid_dir], timeout=120)


def _waits_with_a_child(_repo_root: Path, args: argparse.Namespace) -> bool:
    """Wait on a child that runs in its own session, as a real gate's child does.

    Returns:
        True if the child finishes before the worker is stopped.
    """
    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    _wait_on_a_child(str(args.pid_dir))
    return True


def _waits_with_children_in_threads(_repo_root: Path, args: argparse.Namespace) -> bool:
    """Wait on two children from two threads, as the gates that fan out do.

    A stop in the main thread does not reach the threads, so this gate does
    not unwind until its children end.

    Returns:
        True if both threads finish before the worker is stopped.
    """
    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    with ThreadPoolExecutor(max_workers=2) as threads:
        list(threads.map(_wait_on_a_child, [str(args.pid_dir)] * 2))
    return True


class RewritesItsMessageError(Exception):
    """Its ``__init__`` changes the message, so a rebuilt copy reads differently."""

    def __init__(self, key: str) -> None:
        super().__init__(f"duplicate key {key!r}")


class TwoArgumentError(Exception):
    """Its ``__init__`` needs two arguments, so it cannot be rebuilt from ``args``."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def _raises_an_error_that_rewrites_its_message(_root: Path, _args: argparse.Namespace) -> bool:
    message = "name"
    raise RewritesItsMessageError(message)


def _raises_a_two_argument_error(_root: Path, _args: argparse.Namespace) -> bool:
    message = "the scan failed"
    raise TwoArgumentError(message, 3)


def _raises_a_standard_error_with_fields(_root: Path, _args: argparse.Namespace) -> bool:
    """Its ``args`` do not rebuild it (they hold no file name), and its pickle does.

    Raises:
        FileNotFoundError: The fixture reports a missing script and its file name.
    """
    raise FileNotFoundError(2, "No such file or directory", "scripts/gone.py")


def _prints_carriage_returns(_repo_root: Path, _args: argparse.Namespace) -> bool:
    sys.stdout.write("progress 10%\rprogress 100%\r\n")
    return True


def _sleeps_briefly(_repo_root: Path, _args: argparse.Namespace) -> bool:
    time.sleep(SLEEP_SECONDS)
    return True


def _leaves_a_thread(_repo_root: Path, args: argparse.Namespace) -> bool:
    # A worker that ends waits for a thread that is not a daemon.
    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    threading.Thread(target=time.sleep, args=(args.thread_seconds,), daemon=args.daemon).start()
    return True


def _starts_pytest(_repo_root: Path, args: argparse.Namespace) -> bool:
    # One child pytest in ``args.pytest_dir``, where the test put a test file.
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    return run_subprocess(command, cwd=Path(args.pytest_dir))[0] == 0


def _reads_what_the_worker_adopted(_repo_root: Path, _args: argparse.Namespace) -> bool:
    return ADOPTED == ["adopted"]


def adopt(state: str) -> None:
    """Worker initializer: keep the state, so a gate can show the worker has it."""
    ADOPTED.append(state)


PASSES = 0
FAILS_WITH_OUTCOME = 1
RAISES = 2
EXITS = 3
DIES = 4
PRINTS_FROM_A_CHILD = 5
UNPICKLABLE_VALUE = 6
UNPICKLABLE_ERROR = 7
READS_QUICK = 8
WRITES_TO_STDERR = 9
WAITS_TO_BE_KILLED = 10
WRITES_TO_BOTH_STREAMS = 11
WAITS_WITH_A_CHILD = 12
WAITS_WITH_CHILDREN_IN_THREADS = 13
REWRITES_ITS_MESSAGE = 14
TWO_ARGUMENT_ERROR = 15
PRINTS_CARRIAGE_RETURNS = 16
SLEEPS_BRIEFLY = 17
READS_WHAT_THE_WORKER_ADOPTED = 18
STANDARD_ERROR_WITH_FIELDS = 19
READS_MARKER_POLICY = 20
COMPLAINS_THEN_DIES = 21
LEAVES_A_THREAD = 22
STARTS_PYTEST = 23

GATES = (
    SimpleNamespace(run=_passes),
    SimpleNamespace(run=_fails_with_outcome),
    SimpleNamespace(run=_raises),
    SimpleNamespace(run=_exits),
    SimpleNamespace(run=_dies),
    SimpleNamespace(run=_prints_from_a_child),
    SimpleNamespace(run=_returns_an_unpicklable_value),
    SimpleNamespace(run=_raises_an_unpicklable_error),
    SimpleNamespace(run=_reads_quick),
    SimpleNamespace(run=_writes_to_stderr),
    SimpleNamespace(run=_waits_to_be_killed),
    SimpleNamespace(run=_writes_to_both_streams),
    SimpleNamespace(run=_waits_with_a_child),
    SimpleNamespace(run=_waits_with_children_in_threads),
    SimpleNamespace(run=_raises_an_error_that_rewrites_its_message),
    SimpleNamespace(run=_raises_a_two_argument_error),
    SimpleNamespace(run=_prints_carriage_returns),
    SimpleNamespace(run=_sleeps_briefly),
    SimpleNamespace(run=_reads_what_the_worker_adopted),
    SimpleNamespace(run=_raises_a_standard_error_with_fields),
    SimpleNamespace(run=_reads_marker_policy),
    SimpleNamespace(run=_complains_then_dies),
    SimpleNamespace(run=_leaves_a_thread),
    SimpleNamespace(run=_starts_pytest),
)

REGISTRY = (__name__, "GATES")
