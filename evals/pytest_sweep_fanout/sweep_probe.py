"""Find the tests of a module that need the real gate sweep.

The probe replaces ``workflow_validator_inventory.observe_gates`` with a stub that
raises when the root is this repository, so the sweep itself never runs. Each test that
fails with the marker needs the sweep. Under xdist, each of them can land on its own
worker and pay for its own sweep. A call on a fixture directory runs unchanged.
"""

from __future__ import annotations

import contextlib
import io
import sys
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from argparse import Namespace
    from collections.abc import Callable
    from pathlib import Path

    from tests.validation.workflow_validator_inventory import Observed

    Gates = list[tuple[str, Callable[[Path, Namespace], bool | None]]]

_MARKER = "SWEEP-REACHED-BY-THIS-TEST"
_INVENTORY = "workflow_validator_inventory"


class SweepProbe:
    """Pytest plugin that records each test that reaches the sweep."""

    def __init__(self, repo_root: Path) -> None:
        self._repo_root = repo_root.resolve()
        self.reached: set[str] = set()

    def pytest_collection_finish(self) -> None:
        inventory = sys.modules[_INVENTORY]
        real = inventory.observe_gates

        def stub(gates: Gates, root: Path, args: Namespace, validation_dir: Path) -> Observed:
            if root.resolve() == self._repo_root:
                raise RuntimeError(_MARKER)
            result: Observed = real(gates, root, args, validation_dir)
            return result

        inventory.__dict__["observe_gates"] = stub

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.failed and _MARKER in str(report.longrepr):
            self.reached.add(report.nodeid)


def sweep_tests(repo_root: Path, module: str) -> list[str]:
    """Run ``module`` once in this process with the stub.

    Returns:
        The node IDs of the tests that need the real sweep.

    Raises:
        ValueError: no test reached the sweep, so the probe measured nothing.
    """
    probe = SweepProbe(repo_root)
    options = ["-q", "-p", "no:xdist", "-p", "no:cacheprovider"]
    output = io.StringIO()
    with contextlib.chdir(repo_root), contextlib.redirect_stdout(output):
        pytest.main([module, *options], plugins=[probe])
    if not probe.reached:
        message = f"no test of {module} reached the sweep: {output.getvalue()[-600:]}"
        raise ValueError(message)
    return sorted(probe.reached)
