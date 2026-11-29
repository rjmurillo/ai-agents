"""``RunBackedPopen`` starts no process, so no cleanup path may signal it."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from scripts.validation import subprocess_runner
from tests.validation.pre_pr_main_helpers import RunBackedPopen


def test_a_failed_wait_cannot_signal_the_stand_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cleanup after a failed wait reads the child's pid, or calls ``kill`` on Windows."""
    signals: list[tuple[object, int]] = []

    def failed_run(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("the wait failed")

    monkeypatch.setattr(subprocess, "run", failed_run)
    monkeypatch.setattr(subprocess, "Popen", RunBackedPopen)
    for name in ("kill", "killpg"):
        if hasattr(os, name):  # no killpg on Windows
            monkeypatch.setattr(os, name, lambda target, sig: signals.append((target, sig)))

    with pytest.raises(AssertionError, match="nothing may signal it") as raised:
        subprocess_runner._run_subprocess([sys.executable, "--version"])

    # Windows rejects the stand-in at job assignment, before the wait runs.
    expected = OSError if sys.platform == "win32" else RuntimeError
    assert isinstance(raised.value.__context__, expected)
    assert signals == []


def test_the_stand_in_gives_no_pid() -> None:
    with pytest.raises(AssertionError, match="nothing may signal it"):
        _ = RunBackedPopen(["tool"]).pid


def test_the_stand_in_refuses_a_direct_kill() -> None:
    with pytest.raises(AssertionError, match="nothing may signal it"):
        RunBackedPopen(["tool"]).kill()
