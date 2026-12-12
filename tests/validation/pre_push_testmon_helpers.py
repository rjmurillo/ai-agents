"""Shared fixtures and helpers for the pre-push testmon tests (issue #6239).

Imported by test_pre_push_*.py. The name does not match `test_*.py`, so pytest
never walks it.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import git_hook_policy

if TYPE_CHECKING:
    from collections.abc import Sequence

CONFIG_ERROR_EXIT = 2


def testmon(tmp_path: Path) -> list[list[str]]:
    return git_hook_policy._testmon_commands(tmp_path)


@pytest.fixture
def default_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(git_hook_policy.PYTEST_FULL_SUITE_LOCALLY_ENV, raising=False)
    monkeypatch.delenv(git_hook_policy.PYTEST_WORKERS_ENV, raising=False)
    monkeypatch.delenv(git_hook_policy.PYTEST_WORKER_CAP_ENV, raising=False)
    monkeypatch.delenv(git_hook_policy.PYTEST_CPU_RESERVE_ENV, raising=False)
    monkeypatch.delenv("COVERAGE_CORE", raising=False)
    # A pre-push lane runs this suite with its own TESTMON_DATAFILE (issue #6477).
    # The hook reads that variable, so an inherited one would move the database
    # these tests build under tmp_path.
    monkeypatch.delenv("TESTMON_DATAFILE", raising=False)
    monkeypatch.delenv(git_hook_policy.TESTMON_NO_SEED_ENV, raising=False)
    # Issue #6200: with no database the hook collects instead of running. Most
    # tests cover the run itself, so they start from the run path. The cold
    # deferral tests restore the real function.
    monkeypatch.setattr(git_hook_policy, "_should_defer_cold_selection", lambda *_a, **_k: False)
    # No test may reach the network: the seed fetch is stubbed to "no seed".
    monkeypatch.setattr(
        git_hook_policy.testmon_seed,
        "fetch_seed",
        lambda _root, **_kw: git_hook_policy.testmon_seed.SeedResult(False, "stubbed in tests"),
    )


def record_runs(
    monkeypatch: pytest.MonkeyPatch, returncode: int = 0, stderr: str = ""
) -> list[list[str]]:
    """Replace the subprocess boundary and return the argv list it receives."""
    seen: list[list[str]] = []

    def fake(command: list[str], *_a: object, **_k: object) -> subprocess.CompletedProcess[str]:
        seen.append(list(command))
        return subprocess.CompletedProcess(command, returncode, "", stderr)

    monkeypatch.setattr(git_hook_policy, "_run_command", fake)
    monkeypatch.setattr(git_hook_policy, "_print_process_output", lambda _r: None)
    return seen


def stub_pytest_resources(monkeypatch: pytest.MonkeyPatch, cpus: int) -> None:
    """Make ``run_pytest`` see ``cpus`` CPUs and no container clamp."""
    monkeypatch.setattr(git_hook_policy, "_container_clamped", lambda seconds: seconds)
    monkeypatch.setattr(git_hook_policy, "_visible_cpu_count", lambda: cpus)


def arrange_pytest_run(
    monkeypatch: pytest.MonkeyPatch,
    commands: Sequence[list[str]],
    budget_seconds: float,
    cpus: int = 4,
) -> None:
    """Give ``run_pytest`` these commands, this suite budget and ``cpus`` CPUs."""
    monkeypatch.setattr(git_hook_policy, "_resolve_pytest_commands", lambda _root: commands)
    monkeypatch.setattr(git_hook_policy, "_suite_budget_seconds", lambda: budget_seconds)
    stub_pytest_resources(monkeypatch, cpus)


class FakeChild:
    """A started child for the stop logic: it never exits on its own and has no real pid.

    ``kill`` records the call, so a test sees a run that stopped the child itself instead of
    its group.
    """

    def __init__(self, pid: int = 424242) -> None:
        self.pid = pid
        self._killed = False

    @property
    def killed(self) -> bool:
        return self._killed

    def poll(self) -> None:
        """The child never exits on its own, so it has no return code."""

    def kill(self) -> None:
        self._killed = True
