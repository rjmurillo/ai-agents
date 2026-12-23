"""A pytest plugin that writes which tests passed. It runs inside the grading jail.

The grader copies this file next to the workspace and loads it with `-p fd_report`. It must
import nothing from this package, because the package is not visible in the jail.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

TARGET = "FD_REPORT"
PASS, SKIP, FAIL = "pass", "skip", "fail"
# Later wins: a unit passes only when nothing in it was skipped or failed.
ORDER = (PASS, SKIP, FAIL)
UNITS: dict[str, str] = {}


def unit(nodeid: str) -> str:
    """Name the unit of a test: its function with all parameter sets, as `module.Class::name`.

    Returns:
        The unit name.
    """
    path, *names = nodeid.partition("[")[0].split("::")
    module = path.removesuffix(".py").replace("/", ".")
    return "::".join([".".join([module, *names[:-1]]), *names[-1:]])


def note(nodeid: str, word: str) -> None:
    """Record one report of a unit."""
    name = unit(nodeid)
    UNITS[name] = max(UNITS.get(name, PASS), word, key=ORDER.index)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record a finished test, a skip, and a setup or teardown that failed."""
    if report.failed:
        note(report.nodeid, FAIL)
    elif report.skipped:
        note(report.nodeid, SKIP)
    elif report.when == "call":
        note(report.nodeid, PASS)


def pytest_collectreport(report: pytest.CollectReport) -> None:
    """Record a test file that cannot be imported."""
    if report.failed:
        note(report.nodeid, FAIL)


def pytest_sessionfinish() -> None:
    """Write one line for each unit: its word, then its name. A cut-off run writes none."""
    lines = [f"{word} {name}\n" for name, word in UNITS.items()]
    Path(os.environ[TARGET]).write_text("".join(lines), encoding="utf-8")
