"""Cost check for the shim timeout in .claude/lib/hook_dispatch_timeout.py (issue #8031).

A wall clock on a real hung shim used to hold one fact: the dispatcher gives the shim timeout to
the child process, so a hung shim ends at its bound. A fake subprocess.run holds it now. It records
the timeout it receives and spawns nothing, so a loaded runner cannot change the answer. The
negative control runs the same check on a copy of run_timed_shim that drops the timeout.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import FunctionType

import pytest

from tests.step_mutants import mutant_of
from tests.test_hook_dispatch import hook_dispatch

_SHIM = "shim.py"
_TIMEOUT = 0.1
_ENTRY_POINTS = ["run_dispatch", "run_permission_dispatch"]


def _assert_the_timeout_reaches_the_child(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry_point: str, run_timed: FunctionType
) -> None:
    """Dispatch one timed shim through ``entry_point`` and read the timeout the child gets."""
    (tmp_path / _SHIM).write_text("pass\n", encoding="utf-8")
    seen: list[float | None] = []

    def fake_run(
        argv: list[str],
        *,
        input: bytes,
        stdout: int | None,
        stderr: int | None,
        check: bool,
        timeout: float | None,
    ) -> subprocess.CompletedProcess[bytes]:
        seen.append(timeout)
        return subprocess.CompletedProcess(argv, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(hook_dispatch, "_run_timed_shim", run_timed)

    getattr(hook_dispatch, entry_point)(tmp_path, [_SHIM], b"{}", {_SHIM: _TIMEOUT})

    assert seen == [_TIMEOUT], f"the child must get a {_TIMEOUT}s shim timeout, it got {seen}"


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
def test_the_shim_timeout_reaches_the_child_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry_point: str
) -> None:
    run_timed = sys.modules["hook_dispatch_timeout"].run_timed_shim
    _assert_the_timeout_reaches_the_child(monkeypatch, tmp_path, entry_point, run_timed)


@pytest.mark.parametrize("entry_point", _ENTRY_POINTS)
def test_the_timeout_check_fails_when_the_child_gets_no_timeout(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry_point: str
) -> None:
    """Negative control: the same check on a launcher that runs the child without a bound."""
    unbounded = mutant_of(
        sys.modules["hook_dispatch_timeout"],
        "run_timed_shim",
        "timeout=timeout_sec,",
        "timeout=None,",
    )
    assert isinstance(unbounded, FunctionType)

    with pytest.raises(AssertionError, match="the child must get"):
        _assert_the_timeout_reaches_the_child(monkeypatch, tmp_path, entry_point, unbounded)
