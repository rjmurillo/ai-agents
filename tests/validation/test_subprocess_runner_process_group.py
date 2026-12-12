"""Process-group cleanup tests for the shared subprocess wrapper."""

from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from scripts.validation import subprocess_runner
from scripts.validation.subprocess_runner import _run_subprocess
from tests.step_mutants import function_mutant_of
from tests.validation.subprocess_runner_helpers import (
    POSIX_ONLY,
    block_group_signals,
    child,
    kill_if_alive,
    pin_in_rebuilt,
    read_pid,
    wait_dead,
)
from tests.validation.subprocess_runner_timeout_helpers import (
    _CHILD_SLEEP,
    _GRANDCHILD_PARENT,
    _TIMEOUT_SECONDS,
    _fake_popen,
    _TimedOutPopen,
)

if TYPE_CHECKING:
    from types import FunctionType

_DRAIN_SECONDS = 7  # not the default, so a read with the wrong bound is seen
_DRAIN_ANCHOR = "_communicate_with_partial(proc, timeout=_DRAIN_TIMEOUT)"


def _assert_the_read_after_the_kill_is_bounded(
    monkeypatch: pytest.MonkeyPatch, reap_copy: FunctionType | None = None
) -> None:
    monkeypatch.setattr(subprocess_runner, "_DRAIN_TIMEOUT", _DRAIN_SECONDS)
    if reap_copy is not None:
        # The copy reads its own ``_DRAIN_TIMEOUT``, so the constant goes into its globals.
        monkeypatch.setattr(subprocess_runner, "_reap_timed_out", reap_copy)
        pin_in_rebuilt(monkeypatch, reap_copy, _DRAIN_TIMEOUT=_DRAIN_SECONDS)
    block_group_signals(monkeypatch)  # no group of its own, so the child itself is killed
    # An escaped grandchild holds the pipe, so every read times out.
    proc = _TimedOutPopen(b"PARENT-READY", None, drained=None)
    monkeypatch.setattr(subprocess, "Popen", _fake_popen(proc))

    exit_code, stdout, stderr = _run_subprocess(["fake"], timeout=_TIMEOUT_SECONDS)

    expected = (("read", _TIMEOUT_SECONDS), ("kill",), ("read", _DRAIN_SECONDS))
    assert proc.events == expected, (
        f"the child saw {proc.events}, not a read, the kill, then a {_DRAIN_SECONDS}s drain"
    )
    assert exit_code == -1
    assert "PARENT-READY" in stdout
    assert f"Command timed out after {_TIMEOUT_SECONDS}s" in stderr


@POSIX_ONLY
def test_the_drain_check_passes_on_an_unchanged_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    """Identity control: ``_reap_timed_out`` rebuilt from itself must pass the check."""
    unchanged = function_mutant_of(
        subprocess_runner, "_reap_timed_out", _DRAIN_ANCHOR, _DRAIN_ANCHOR
    )
    _assert_the_read_after_the_kill_is_bounded(monkeypatch, unchanged)


@POSIX_ONLY
def test_the_drain_check_fails_when_the_read_after_the_kill_has_no_bound(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a copy whose read waits for the pipe to close."""
    unbounded = function_mutant_of(
        subprocess_runner,
        "_reap_timed_out",
        _DRAIN_ANCHOR,
        "_communicate_with_partial(proc, timeout=None)",
    )
    message = f"('read', None)), not a read, the kill, then a {_DRAIN_SECONDS}s drain"
    with pytest.raises(AssertionError, match=re.escape(message)):
        _assert_the_read_after_the_kill_is_bounded(monkeypatch, unbounded)


# ---------------------------------------------------------------------------
# _run_subprocess: the whole process group dies on timeout (issue #6412)
# ---------------------------------------------------------------------------


@POSIX_ONLY
class TestRunSubprocessTimeoutKillsProcessGroup:
    def test_grandchild_does_not_outlive_the_timeout(self, tmp_path: Path) -> None:
        pid_file = tmp_path / "grandchild.pid"
        body = _GRANDCHILD_PARENT.format(extra="")
        grandchild = 0
        try:
            exit_code, stdout, stderr = _run_subprocess(
                [sys.executable, "-c", body, str(pid_file)], timeout=_TIMEOUT_SECONDS
            )
            grandchild = read_pid(pid_file)
            survived = not wait_dead(grandchild)
        finally:
            kill_if_alive(grandchild)

        assert exit_code == -1
        assert "PARENT-READY" in stdout, "partial output contract (#4955) must hold"
        assert f"Command timed out after {_TIMEOUT_SECONDS}s" in stderr
        assert survived is False, f"grandchild {grandchild} outlived the timed-out gate"

    # Clock kept: the run ends when the group kill closes the pipe that a real sleeping
    # grandchild holds. A read after the kill that waits for that pipe to close waits out the
    # 60 s sleep, which no step count or injected clock sees; the 20 s bound catches that. A lost
    # group kill is not caught here: it falls back to ``proc.kill()``, the drain gives up after
    # 5 s and the run ends near 6 s, so test_grandchild_does_not_outlive_the_timeout catches it.
    # Measured 2026-12-06 over 3 runs of this test: 1.006 s, 1.005 s and 1.005 s, and 1 s of
    # that is the child timeout. The bound is 20 s, about 20 times the slowest run. A loaded
    # runner can fail this with correct code.
    def test_timeout_returns_promptly_when_a_grandchild_holds_the_pipe(
        self, tmp_path: Path
    ) -> None:
        """The read after the kill must not wait for the grandchild's 60s sleep."""
        pid_file = tmp_path / "grandchild.pid"
        body = _GRANDCHILD_PARENT.format(extra="")
        started = time.monotonic()
        try:
            _run_subprocess([sys.executable, "-c", body, str(pid_file)], timeout=_TIMEOUT_SECONDS)
        finally:
            grandchild = read_pid(pid_file)
            kill_if_alive(grandchild)
        elapsed = time.monotonic() - started
        assert elapsed < 20, f"the timeout path took {elapsed:.1f}s, bound 20s"

    def test_grandchild_that_escaped_the_group_cannot_hang_the_gate(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A grandchild in its own session survives killpg and keeps the pipe open."""
        _assert_the_read_after_the_kill_is_bounded(monkeypatch)

    def test_child_runs_in_its_own_session(self, monkeypatch: pytest.MonkeyPatch) -> None:
        seen: list[object] = []
        real_popen = subprocess.Popen

        def recording(*args: Any, **kwargs: Any) -> subprocess.Popen[str]:
            seen.append(kwargs.get("start_new_session"))
            return real_popen(*args, **kwargs)  # subprocess-encoding: strict-ok

        monkeypatch.setattr(subprocess, "Popen", recording)
        _run_subprocess(child("print('hi')"))
        assert seen == [True]

    def test_timeout_terminates_the_child_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        killed: list[int] = []
        original = subprocess_runner._terminate

        def recording(proc: subprocess.Popen[str], _job: object | None = None) -> None:
            killed.append(proc.pid)
            original(proc)

        monkeypatch.setattr(subprocess_runner, "_terminate", recording)
        _run_subprocess(child(f"import time; time.sleep({_CHILD_SLEEP})"), timeout=1)
        assert len(killed) == 1 and killed[0] > 0

    def test_normal_exit_does_not_signal_any_group(self, monkeypatch: pytest.MonkeyPatch) -> None:
        killed: list[object] = []
        monkeypatch.setattr(
            subprocess_runner,
            "_terminate",
            lambda proc, _job=None: killed.append(proc),
        )
        exit_code, stdout, _stderr = _run_subprocess(child("print('fast')"))
        assert (exit_code, stdout.strip(), killed) == (0, "fast", [])

    def test_nonzero_exit_code_is_preserved(self) -> None:
        exit_code, _stdout, _stderr = _run_subprocess(child("import sys; sys.exit(7)"))
        assert exit_code == 7
