"""Tests for shared validation subprocess behavior."""

from __future__ import annotations

import os
import sys
from unittest.mock import patch

import pytest

from scripts.validation import subprocess_runner
from scripts.validation.evidence import (
    REASON_DIFF_FAILED,
    REASON_PROCESS_SIGNALED,
    REASON_TIMEOUT,
    REASON_TOOL_ABSENT,
)
from scripts.validation.subprocess_runner import classify_subprocess_failure


class _FinishedChild:
    """A child that already exited 0. No process is behind it, so it has no pid to signal.

    A mock here is unsafe: ``os.getpgid`` reads a ``MagicMock`` pid as 1, and
    ``os.killpg(1, ...)`` signals every process the user owns.
    """

    returncode = 0

    def __init__(self, stdout: str, stderr: str) -> None:
        self._output = (stdout, stderr)

    @property
    def pid(self) -> int:
        raise AssertionError("the stand-in child has no process: nothing may signal it")

    def kill(self) -> None:
        """Windows stops a child with ``kill`` and reads no pid. Refuse that route too."""
        raise AssertionError("the stand-in child has no process: nothing may signal it")

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        return self._output

    def __enter__(self) -> _FinishedChild:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


class _FinishedPopen:
    """``Popen`` stand-in: record each command, return a child that already exited."""

    def __init__(self, stdout: str, stderr: str = "") -> None:
        self._output = (stdout, stderr)
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], **_kwargs: object) -> _FinishedChild:
        self.commands.append(command)
        return _FinishedChild(*self._output)


def test_subprocess_resolves_windows_command_shim() -> None:
    with (
        patch.object(
            subprocess_runner,
            "resolve_executable",
            return_value=r"C:\Program Files\nodejs\npx.cmd",
        ) as resolver,
        patch.object(subprocess_runner.subprocess, "Popen", _FinishedPopen("11.17.0\n")) as popen,
    ):
        result = subprocess_runner._run_subprocess(["npx", "--version"])

    assert result == (0, "11.17.0\n", "")
    resolver.assert_called_once_with("npx", env=None)
    assert popen.commands == [[r"C:\Program Files\nodejs\npx.cmd", "--version"]]


def test_subprocess_preserves_explicit_executable_path() -> None:
    with (
        patch.object(subprocess_runner, "resolve_executable") as resolver,
        patch.object(subprocess_runner.subprocess, "Popen", _FinishedPopen("Python\n")) as popen,
    ):
        result = subprocess_runner._run_subprocess([sys.executable, "--version"])

    assert result == (0, "Python\n", "")
    resolver.assert_not_called()
    assert popen.commands == [[sys.executable, "--version"]]


def test_a_failed_wait_cannot_signal_the_stand_in_child(monkeypatch: pytest.MonkeyPatch) -> None:
    """The cleanup after a failed wait reads the child's pid. The stand-in refuses to give one."""
    signals: list[tuple[object, int]] = []

    def failed_wait(self: _FinishedChild, timeout: float | None = None) -> tuple[str, str]:
        raise RuntimeError("the wait failed")

    monkeypatch.setattr(_FinishedChild, "communicate", failed_wait)
    monkeypatch.setattr(subprocess_runner.subprocess, "Popen", _FinishedPopen(""))
    for name in ("kill", "killpg"):
        if hasattr(os, name):  # no killpg on Windows
            monkeypatch.setattr(os, name, lambda target, sig: signals.append((target, sig)))

    with pytest.raises(AssertionError, match="nothing may signal it") as raised:
        subprocess_runner._run_subprocess([sys.executable, "--version"])

    assert isinstance(raised.value.__context__, RuntimeError)
    assert signals == []


def test_the_stand_in_child_refuses_a_direct_kill() -> None:
    with pytest.raises(AssertionError, match="nothing may signal it"):
        _FinishedChild("", "").kill()


class TestClassifySubprocessFailure:
    """A timed-out child and a child that exited non-zero are different findings.

    ``_run_subprocess`` reports a timeout and a missing executable as exit
    ``-1`` with a marker in stderr, and a real child failure as that child's own
    code. Collapsing all three into one reason code costs the reader the first
    diagnostic step, which is what the typed evidence contract exists to avoid
    (issue #5635).
    """

    def test_a_timeout_is_reported_as_a_timeout(self) -> None:
        """Positive: the sentinel exit plus the timeout marker."""
        reason = classify_subprocess_failure(
            -1, "Command timed out after 30s", default=REASON_DIFF_FAILED
        )

        assert reason == REASON_TIMEOUT

    def test_a_timeout_is_recognized_behind_partial_child_stderr(self) -> None:
        """Edge: issue #4955 prepends the child's partial stderr to the marker."""
        reason = classify_subprocess_failure(
            -1,
            "fatal: partial output from the child\nCommand timed out after 30s",
            default=REASON_DIFF_FAILED,
        )

        assert reason == REASON_TIMEOUT

    def test_a_missing_executable_is_reported_as_an_absent_tool(self) -> None:
        """Positive: the other sentinel path."""
        reason = classify_subprocess_failure(
            -1, "Command not found: git", default=REASON_DIFF_FAILED
        )

        assert reason == REASON_TOOL_ABSENT

    def test_a_real_child_failure_keeps_the_caller_s_reason(self) -> None:
        """Negative: only the caller knows what its child was doing."""
        reason = classify_subprocess_failure(
            128, "fatal: bad revision 'origin/main...HEAD'", default=REASON_DIFF_FAILED
        )

        assert reason == REASON_DIFF_FAILED

    def test_the_sentinel_exit_alone_reports_a_signal_not_the_caller_s_reason(
        self,
    ) -> None:
        """Edge: exit -1 with neither marker is a signal, not a timeout.

        Was test_the_sentinel_exit_alone_keeps_the_caller_s_reason, which
        asserted the caller's own reason survived here (issue #5653). It does
        not any more, and the old assertion was the defect: ``_run_subprocess``
        always writes a marker when it returns -1 itself, so a markerless -1
        never came from the wrapper. It is SIGHUP, and handing it back to the
        caller let a signal-killed child be read as that child's own verdict.

        NEGATIVE CONTROL, unchanged and still the point: a classifier keyed on
        the exit code alone returns REASON_TIMEOUT here and mislabels an
        unrecognized failure. The new answer is not a timeout either.
        """
        reason = classify_subprocess_failure(-1, "", default=REASON_DIFF_FAILED)

        assert reason == REASON_PROCESS_SIGNALED
        assert reason != REASON_TIMEOUT

    def test_the_marker_alone_keeps_the_caller_s_reason(self) -> None:
        """Edge: a child that printed the marker text and exited 1 is not a timeout.

        NEGATIVE CONTROL: a classifier keyed on the stderr text alone returns
        REASON_TIMEOUT here, letting a child's own output rename the finding.
        """
        reason = classify_subprocess_failure(
            1, "Command timed out after 30s", default=REASON_DIFF_FAILED
        )

        assert reason == REASON_DIFF_FAILED
