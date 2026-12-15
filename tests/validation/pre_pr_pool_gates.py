"""Gate table for the ``test_pre_pr_pool*.py`` files.

A ``pre_pr_pool`` worker imports its gate table by module name, so the gates a
test hands to a real pool must live in an importable module, not in the test
function. Each entry has the one attribute the worker reads: ``run``.

A gate that waits to be killed reads ``args.pid_dir``, not the environment: a
worker inherits the environment of the forkserver, which one test process
starts once and reuses for every later pool.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

from scripts.validation.evidence import CheckOutcome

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


class GateSignalError(Exception):
    """Stands in for a control-flow exception the runner matches by class."""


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
    raise GateSignalError("the validator raised")


def _exits(_repo_root: Path, _args: argparse.Namespace) -> bool:
    raise SystemExit(3)


def _dies(_repo_root: Path, _args: argparse.Namespace) -> bool:
    os._exit(9)


def _prints_from_a_child(_repo_root: Path, _args: argparse.Namespace) -> bool:
    print("line from the gate")
    subprocess.run([sys.executable, "-c", f"print({CHILD_LINE!r})"], check=True, timeout=60)
    return True


def _returns_an_unpicklable_value(_repo_root: Path, _args: argparse.Namespace) -> object:
    return lambda: True


def _raises_an_unpicklable_error(_repo_root: Path, _args: argparse.Namespace) -> bool:
    raise UnpicklableError("cannot cross")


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
    time.sleep(120)
    return True


def _waits_with_a_child(_repo_root: Path, args: argparse.Namespace) -> bool:
    """Wait on a child that runs in its own session, as a real gate's child does."""
    from scripts.validation.subprocess_runner import _run_subprocess

    (Path(args.pid_dir) / f"{os.getpid()}.pid").write_text("", encoding="utf-8")
    _run_subprocess([sys.executable, "-c", _CHILD_THAT_WAITS, str(args.pid_dir)], timeout=120)
    return True


def adopt(_state: str) -> None:
    """Worker initializer for the test that checks one is accepted."""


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
)

REGISTRY = (__name__, "GATES")
