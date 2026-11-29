"""The stand-in child of test_checks_common.py has no process, so no cleanup path may signal it."""

from __future__ import annotations

import os
import sys

import pytest

from scripts.validation import subprocess_runner
from tests.validation.test_checks_common import _FinishedChild, _FinishedPopen


def test_a_failed_wait_cannot_signal_the_stand_in_child(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cleanup after a failed wait reads the child's pid. The stand-in refuses to give one."""
    calls: list[tuple[object, ...]] = []

    def failed_wait(self: _FinishedChild, timeout: float | None = None) -> tuple[str, str]:
        raise RuntimeError("the wait failed")

    monkeypatch.setattr(_FinishedChild, "communicate", failed_wait)
    monkeypatch.setattr(subprocess_runner.subprocess, "Popen", _FinishedPopen(""))
    for name in ("kill", "killpg", "getpgid"):
        if hasattr(os, name):  # no killpg or getpgid on Windows
            monkeypatch.setattr(os, name, lambda *args: calls.append(args))

    with pytest.raises(AssertionError, match="nothing may signal it") as raised:
        subprocess_runner._run_subprocess([sys.executable, "--version"])

    # Windows rejects the stand-in at job assignment, before the wait runs.
    expected = OSError if sys.platform == "win32" else RuntimeError
    assert isinstance(raised.value.__context__, expected)
    assert calls == []


def test_the_stand_in_child_gives_no_pid() -> None:
    with pytest.raises(AssertionError, match="nothing may signal it"):
        _ = _FinishedChild("", "").pid


def test_the_stand_in_child_refuses_a_direct_kill() -> None:
    with pytest.raises(AssertionError, match="nothing may signal it"):
        _FinishedChild("", "").kill()
