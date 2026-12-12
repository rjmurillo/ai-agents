"""Native Windows integration for ordinary owned validator processes."""

from __future__ import annotations

import ctypes
import subprocess
import sys
import time

import pytest

from scripts.validation import subprocess_runner
from scripts.validation.subprocess_runner import _run_subprocess

pytestmark = [
    pytest.mark.windows_path,
    pytest.mark.skipif(sys.platform != "win32", reason="requires native Windows jobs"),
]


def _assert_process_exited(pid: int) -> None:
    # The module skip already keeps non-Windows runs out. This explicit check
    # lets type checkers skip the Windows-only ctypes APIs below.
    if sys.platform != "win32":
        pytest.skip("requires native Windows jobs")

    # Query only the two process IDs emitted by the benign test program.
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel32.OpenProcess
    open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    open_process.restype = wintypes.HANDLE
    wait = kernel32.WaitForSingleObject
    wait.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    wait.restype = wintypes.DWORD
    close = kernel32.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL

    handle = open_process(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        # ERROR_INVALID_PARAMETER: the terminated process no longer exists.
        assert ctypes.get_last_error() == 87
        return
    try:
        assert wait(handle, 5000) == 0, f"owned process {pid} did not exit"
    finally:
        assert close(handle)


def test_native_windows_job_resumes_and_completes(capsys: pytest.CaptureFixture[str]) -> None:
    result = _run_subprocess(
        [sys.executable, "-c", "import sys; print('ready'); print('done', file=sys.stderr)"],
        timeout=10,
    )

    assert result == (0, "ready\n", "done\n")
    assert not capsys.readouterr().err


# Clock kept: a real Windows job ends a real child and grandchild, and the pipes close with
# them. The run takes the 10 s timeout plus the time to close the pipes, which no step count or
# injected clock sees. Shipped elapsed seconds: NOT MEASURED, because this test runs on Windows
# only and the measuring session ran on Linux. The bound is 25 s, 2.5 times the 10 s timeout
# that is the least this run takes. A loaded runner can fail this with correct code.
def test_native_windows_timeout_reaps_owned_child_and_grandchild(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Both processes have finite lifetimes even if job cleanup regresses. The
    # grandchild inherits stdout and stderr, so its exit also releases the pipes.
    grandchild = (
        "import os, sys, time; "
        "print(f'grandchild:{os.getpid()}', flush=True); "
        "print('grandchild ready', file=sys.stderr, flush=True); time.sleep(40)"
    )
    child = (
        "import os, subprocess, sys, time; "
        "print(f'child:{os.getpid()}', flush=True); "
        "print('child ready', file=sys.stderr, flush=True); "
        "subprocess.Popen([sys.executable, '-c', sys.argv[1]]); time.sleep(40)"
    )
    started = time.monotonic()
    code, stdout, stderr = _run_subprocess([sys.executable, "-c", child, grandchild], timeout=10)
    elapsed = time.monotonic() - started

    assert code == -1
    assert "Command timed out after 10s" in stderr
    assert "child ready" in stderr.splitlines()
    assert "grandchild ready" in stderr.splitlines()
    assert not capsys.readouterr().err  # Neither ownership nor termination downgraded.
    assert elapsed < 25, f"deadline and pipe drain took {elapsed:.1f}s, bound 25s"
    pids = dict(line.split(":", 1) for line in stdout.splitlines())
    assert set(pids) == {"child", "grandchild"}
    assert pids["child"] != pids["grandchild"]
    for pid in pids.values():
        _assert_process_exited(int(pid))


# Clock kept: a real grandchild holds both pipes for 40 s while the run must end after the 10 s
# timeout and the 1 s drain. A regression waits for the grandchild, which no step count or
# injected clock sees. Shipped elapsed seconds: NOT MEASURED, because this test runs on Windows
# only and the measuring session ran on Linux. The bound is 25 s, 2.3 times the 11 s that the
# timeout and drain add up to. A loaded runner can fail this with correct code.
def test_native_windows_partial_output_after_a_failed_drain_has_no_carriage_return(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Only the direct child is stopped, so the grandchild keeps both pipes open
    # and the post-kill drain times out. Both processes have finite lifetimes.
    # The run must end after the 10 s timeout and the 1 s drain, not when the
    # grandchild releases the pipes at 40 s.
    abandoned: list[object] = []
    real_abandon = subprocess_runner._abandon_live_pipe_streams

    def recording(proc: subprocess.Popen[str]) -> None:
        abandoned.append(proc)
        real_abandon(proc)

    monkeypatch.setattr(subprocess_runner, "_terminate", lambda proc, _job=None: proc.kill())
    monkeypatch.setattr(subprocess_runner, "_DRAIN_TIMEOUT", 1)
    monkeypatch.setattr(subprocess_runner, "_abandon_live_pipe_streams", recording)
    child = (
        "import subprocess, sys, time; "
        "print('child out', flush=True); "
        "print('child err', file=sys.stderr, flush=True); "
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(40)']); "
        "time.sleep(40)"
    )

    started = time.monotonic()
    code, stdout, stderr = _run_subprocess([sys.executable, "-c", child], timeout=10)
    elapsed = time.monotonic() - started

    assert code == -1
    assert len(abandoned) == 1, "the drain must time out, or this test proves nothing"
    assert stdout == "child out\n"
    assert stderr == "child err\n\nCommand timed out after 10s"
    assert elapsed < 25, f"abandoning the held pipes took {elapsed:.1f}s, bound 25s"
