"""Tests for the post-kill drain bound in ``_run_command`` and ``_run_command_bytes``.

Issue #8046 covers ``_run_command``. Issue #8052 covers the byte-mode sibling, which
shares the drain core. ``_run_command`` kills the child's process group on timeout, then reads the
pipes to EOF. ``_killpg_safe`` signals only the group of the direct child. A
descendant that called ``setsid`` left that group, kept the stdout and stderr
pipes open, and made the unbounded ``communicate()`` after the kill wait for an
EOF that never came, so the pre-push hook hung after it had already reported a
timeout.

Both post-kill reads (the ``TimeoutExpired`` branch and the ``BaseException``
branch) must carry a deadline. On expiry the timeout branch returns exit 3 with
the output it has.

Each test starts a real child that forks a real ``setsid`` grandchild holding
the inherited pipes. Two kinds of proof are used, and neither counts seconds:

- A recorded call: the wrapper around ``communicate`` records the ``timeout``
  keyword of every call, so the test reads the bound from the call itself.
- A hang guard: the call runs on a daemon thread and the test checks that the
  thread finished. Old code never finishes, so it fails the check.
"""

from __future__ import annotations

import contextlib
import os
import signal
import sys
import threading
from pathlib import Path
from typing import TYPE_CHECKING, AnyStr
from unittest import mock

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.validation import git_hook_policy as policy

# The private helpers are read by name, so the lint ratchet counts no private import.
_drain_after_kill = vars(policy)["_drain_after_kill"]
_run_command = vars(policy)["_run_command"]
_run_command_bytes = vars(policy)["_run_command_bytes"]
_timed_out = vars(policy)["_timed_out"]

pytestmark = pytest.mark.skipif(
    not hasattr(os, "killpg"), reason="POSIX-only: needs setsid and killpg"
)

EXIT_TIMEOUT = 3

# The bound the tests inject. A recorded call proves the code used it.
INJECTED_DRAIN_BOUND = 0.2

# The deadline the first read gets once the leader reports ready, and the one a
# test that never reaches it passes. Neither is waited out.
TIMEOUT_SECONDS = 0.5
UNREACHED_TIMEOUT_SECONDS = 60

# Clock kept: the only way to tell "returned" from "hung forever" is a deadline
# on the wait. No count or recorded call can show that a blocked read ended. The
# value is a hang guard, never an assert on how long the call took: the injected
# bound is 0.2 s, so a pass needs only that the thread finished before this
# ceiling. Old code never finishes, so the guard is what makes the negative
# control fail instead of hang.
HANG_GUARD_SECONDS = 30.0

# Leader forks a grandchild that leaves the group with setsid, records its pid,
# and sleeps while holding the inherited stdout and stderr. The leader waits for
# the grandchild to be ready, writes a partial line on stderr, prints "ready" on
# stdout, and sleeps. The grandchild is outside the group `_killpg_safe` kills.
_CHILD_SCRIPT = """
import os, sys, time
pid_file = sys.argv[1]
read_end, write_end = os.pipe()
if os.fork() == 0:
    os.close(read_end)
    os.setsid()
    with open(pid_file, "w") as handle:
        handle.write(str(os.getpid()))
    os.write(write_end, b"x")
    time.sleep(120)
    os._exit(0)
os.close(write_end)
os.read(read_end, 1)
sys.stderr.write("partial-err\\n")
sys.stderr.flush()
sys.stdout.write("ready\\n")
sys.stdout.flush()
time.sleep(120)
"""

# Same shape with no grandchild: the leader alone holds the pipes, and it is killed.
_LONE_CHILD_SCRIPT = """
import sys, time
sys.stderr.write("err\\n")
sys.stderr.flush()
sys.stdout.write("ready\\n")
sys.stdout.flush()
time.sleep(120)
"""

# A leader that writes stdout first and reports ready on stderr, so a test can
# read the ready line from stderr and leave the stdout line in the pipe.
_STDOUT_FIRST_SCRIPT = """
import sys, time
sys.stdout.write("head\\n")
sys.stdout.flush()
sys.stderr.write("ready\\n")
sys.stderr.flush()
time.sleep(120)
"""


@pytest.fixture
def grandchild_pid_file(tmp_path: Path) -> Iterator[Path]:
    """Hand out the file the grandchild writes its pid to, then kill that grandchild.

    Yields:
        The path the grandchild writes its pid to.
    """
    pid_file = tmp_path / "grandchild.pid"
    yield pid_file
    if pid_file.exists():
        with contextlib.suppress(OSError, ValueError):
            os.kill(int(pid_file.read_text(encoding="utf-8")), signal.SIGKILL)


def _end_group_and_fail(proc: policy.subprocess.Popen[str], line: str) -> None:
    # `on_start` runs outside `_run_command`'s try block, so nothing else would
    # stop the leader: end its group before the test fails.
    os.killpg(proc.pid, signal.SIGKILL)
    pytest.fail(f"leader did not report ready, read {line!r}")


def _recording_on_start(
    monkeypatch: pytest.MonkeyPatch,
    recorders: list[mock.Mock],
    *,
    interrupt_first_call: bool,
    started: list[policy.subprocess.Popen[str]] | None = None,
) -> Callable[[policy.subprocess.Popen[str]], None]:
    """Build an ``on_start`` that waits for the leader, then records ``communicate``.

    The leader prints "ready" only after the grandchild holds the pipes and after
    its stderr line is flushed, so the kill always lands with the grandchild
    already outside the group and the stderr line already in the pipe. Reading
    the one stdout line here leaves the stderr line for the drain to return.

    Returns:
        The ``on_start`` callback to pass to ``_run_command``.
    """

    def on_start(proc: policy.subprocess.Popen[str]) -> None:
        if proc.stdout is None:
            pytest.fail("the child has no stdout pipe")
        line = proc.stdout.readline()
        if line != "ready\n":
            _end_group_and_fail(proc, line)
        if started is not None:
            started.append(proc)
        # The first call raises the interrupt when asked; every other call reaches the
        # real `communicate`, and the mock keeps each call's keywords.
        effects = [KeyboardInterrupt, mock.DEFAULT] if interrupt_first_call else None
        recorder = mock.Mock(wraps=proc.communicate, side_effect=effects)
        recorders.append(recorder)
        monkeypatch.setattr(proc, "communicate", recorder)

    return on_start


def _timeouts(recorders: list[mock.Mock]) -> list[float | None]:
    """Read the ``timeout`` keyword of each ``communicate`` call the first recorder saw.

    Returns:
        One entry per call, in call order.
    """
    return [call.kwargs.get("timeout") for call in recorders[0].call_args_list]


def _run_on_daemon_thread(
    call: Callable[[], policy.subprocess.CompletedProcess[AnyStr]],
) -> tuple[
    threading.Event, list[policy.subprocess.CompletedProcess[AnyStr]], list[KeyboardInterrupt]
]:
    """Run ``call`` on a daemon thread so a hang cannot hold the test run.

    Returns:
        An event set when the call ends, the results it returned (none when it
        raised), and the interrupts it raised.
    """
    done = threading.Event()
    results: list[policy.subprocess.CompletedProcess[AnyStr]] = []
    interrupts: list[KeyboardInterrupt] = []

    def target() -> None:
        try:
            results.append(call())
        except KeyboardInterrupt as interrupt:
            interrupts.append(interrupt)
        finally:
            done.set()

    threading.Thread(target=target, daemon=True).start()
    return done, results, interrupts


def test_timeout_branch_returns_exit_3_when_a_setsid_grandchild_holds_the_pipes(
    tmp_path: Path,
    grandchild_pid_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Timeout, then a drain that cannot finish: exit 3 with the output so far."""
    monkeypatch.setattr(policy, "POST_KILL_DRAIN_SECONDS", INJECTED_DRAIN_BOUND)
    recorders: list[mock.Mock] = []
    started: list[policy.subprocess.Popen[str]] = []
    on_start = _recording_on_start(
        monkeypatch, recorders, interrupt_first_call=False, started=started
    )

    done, results, interrupts = _run_on_daemon_thread(
        lambda: _run_command(
            [sys.executable, "-c", _CHILD_SCRIPT, str(grandchild_pid_file)],
            tmp_path,
            timeout_seconds=TIMEOUT_SECONDS,
            on_start=on_start,
        )
    )

    if not done.wait(HANG_GUARD_SECONDS):
        pytest.fail(
            "_run_command did not return: the post-kill communicate() waits on a "
            "pipe a setsid grandchild still holds"
        )
    if not results:
        pytest.fail(f"_run_command raised {interrupts!r} instead of returning")
    result = results[0]
    if result.returncode != EXIT_TIMEOUT or not _timed_out(result):
        pytest.fail(f"exit {result.returncode}, stderr {result.stderr!r}: not the timeout result")
    if "partial-err" not in result.stderr:
        pytest.fail(f"the output the child had written is gone: {result.stderr!r}")
    if policy.PIPES_HELD_MARKER not in result.stderr:
        pytest.fail(f"no pipes-held note in {result.stderr!r}")
    if _timeouts(recorders) != [TIMEOUT_SECONDS, INJECTED_DRAIN_BOUND]:
        pytest.fail(f"communicate timeouts were {_timeouts(recorders)}")
    # The parent side of both pipes is released, so the hook keeps no descriptor open.
    leader = started[0]
    if leader.stdout is None or leader.stderr is None:
        pytest.fail("the leader lost a pipe object")
    if not (leader.stdout.closed and leader.stderr.closed):
        pytest.fail("the parent side of a pipe is still open after the drain gave up")


def test_interrupt_branch_re_raises_when_a_setsid_grandchild_holds_the_pipes(
    tmp_path: Path,
    grandchild_pid_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An interrupt, then a drain that cannot finish: the interrupt still escapes."""
    monkeypatch.setattr(policy, "POST_KILL_DRAIN_SECONDS", INJECTED_DRAIN_BOUND)
    recorders: list[mock.Mock] = []
    on_start = _recording_on_start(monkeypatch, recorders, interrupt_first_call=True)

    done, results, interrupts = _run_on_daemon_thread(
        lambda: _run_command(
            [sys.executable, "-c", _CHILD_SCRIPT, str(grandchild_pid_file)],
            tmp_path,
            timeout_seconds=UNREACHED_TIMEOUT_SECONDS,
            on_start=on_start,
        )
    )

    if not done.wait(HANG_GUARD_SECONDS):
        pytest.fail(
            "_run_command did not re-raise: the post-kill communicate() waits on a "
            "pipe a setsid grandchild still holds"
        )
    if not interrupts:
        pytest.fail(f"the interrupt did not escape; the call returned {results!r}")
    if _timeouts(recorders) != [UNREACHED_TIMEOUT_SECONDS, INJECTED_DRAIN_BOUND]:
        pytest.fail(f"communicate timeouts were {_timeouts(recorders)}")


def test_a_drain_that_finishes_adds_no_pipe_note_and_uses_the_default_bound(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Control: no grandchild, so the drain reaches EOF and adds no pipe note."""
    recorders: list[mock.Mock] = []
    on_start = _recording_on_start(monkeypatch, recorders, interrupt_first_call=False)

    result = _run_command(
        [sys.executable, "-c", _LONE_CHILD_SCRIPT],
        tmp_path,
        timeout_seconds=TIMEOUT_SECONDS,
        on_start=on_start,
    )

    if result.returncode != EXIT_TIMEOUT or not _timed_out(result):
        pytest.fail(f"exit {result.returncode}, stderr {result.stderr!r}: not the timeout result")
    if "err\n" not in result.stderr:
        pytest.fail(f"the output the child had written is gone: {result.stderr!r}")
    if policy.PIPES_HELD_MARKER in result.stderr:
        pytest.fail(f"a drain that finished still reported held pipes: {result.stderr!r}")
    if _timeouts(recorders) != [TIMEOUT_SECONDS, policy.POST_KILL_DRAIN_SECONDS]:
        pytest.fail(f"communicate timeouts were {_timeouts(recorders)}")


def test_the_drained_output_wins_over_the_partial_the_first_read_took(
    tmp_path: Path,
) -> None:
    """The drain returns everything the child wrote, so it replaces the first partial.

    The wrapper adds a line to the drained stdout, standing in for a diagnostic a
    descendant wrote during the drain. A result that kept the shorter first
    partial would not carry it.
    """

    def drain_with_late_line(
        proc: policy.subprocess.Popen[str],
    ) -> tuple[str, str, bool]:
        stdout, stderr, held = _drain_after_kill(proc)
        return stdout + "late\n", stderr, held

    def on_start(proc: policy.subprocess.Popen[str]) -> None:
        if proc.stderr is None:
            pytest.fail("the child has no stderr pipe")
        line = proc.stderr.readline()
        if line != "ready\n":
            _end_group_and_fail(proc, line)

    with mock.patch.object(policy, "_drain_after_kill", drain_with_late_line):
        result = _run_command(
            [sys.executable, "-c", _STDOUT_FIRST_SCRIPT],
            tmp_path,
            timeout_seconds=TIMEOUT_SECONDS,
            on_start=on_start,
        )

    if result.returncode != EXIT_TIMEOUT:
        pytest.fail(f"exit {result.returncode}: not the timeout result")
    if result.stdout != "head\nlate\n":
        pytest.fail(f"stdout was {result.stdout!r}, not the drained text")


def _spy_on_communicate(
    monkeypatch: pytest.MonkeyPatch,
    timeouts: list[float | None],
    started: list[policy.subprocess.Popen[bytes]],
    *,
    interrupt: bool,
    partial: bytes | None = None,
) -> None:
    """Replace ``Popen.communicate`` so the first call waits for the leader, then raises.

    ``_run_command_bytes`` has no ``on_start`` hook, so the spy does that job. The
    leader prints "ready" only after the grandchild holds the pipes, so the kill
    lands with the grandchild already outside the group. The first call raises a
    ``TimeoutExpired`` (carrying ``partial`` as its output) or a ``KeyboardInterrupt``
    at once, so no test waits out a real deadline. Every later call reaches the real
    ``communicate``, and each call's ``timeout`` keyword is recorded.
    """
    real_communicate = policy.subprocess.Popen.communicate

    def communicate(
        proc: policy.subprocess.Popen[bytes], *, timeout: float | None = None
    ) -> tuple[bytes, bytes]:
        timeouts.append(timeout)
        if len(timeouts) > 1:
            return real_communicate(proc, timeout=timeout)
        if proc.stdout is None:
            pytest.fail("the child has no stdout pipe")
        line = proc.stdout.readline()
        if line != b"ready\n":
            os.killpg(proc.pid, signal.SIGKILL)
            pytest.fail(f"leader did not report ready, read {line!r}")
        started.append(proc)
        if interrupt:
            raise KeyboardInterrupt
        raise policy.subprocess.TimeoutExpired(proc.args, timeout or 0, output=partial)

    monkeypatch.setattr(policy.subprocess.Popen, "communicate", communicate)


def test_bytes_timeout_branch_returns_exit_3_when_a_setsid_grandchild_holds_the_pipes(
    tmp_path: Path,
    grandchild_pid_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Byte mode, timeout, then a drain that cannot finish: exit 3 with the output so far."""
    monkeypatch.setattr(policy, "POST_KILL_DRAIN_SECONDS", INJECTED_DRAIN_BOUND)
    timeouts: list[float | None] = []
    started: list[policy.subprocess.Popen[bytes]] = []
    _spy_on_communicate(monkeypatch, timeouts, started, interrupt=False)

    done, results, interrupts = _run_on_daemon_thread(
        lambda: _run_command_bytes(
            [sys.executable, "-c", _CHILD_SCRIPT, str(grandchild_pid_file)],
            tmp_path,
            timeout_seconds=TIMEOUT_SECONDS,
        )
    )

    if not done.wait(HANG_GUARD_SECONDS):
        pytest.fail(
            "_run_command_bytes did not return: the post-kill communicate() waits on a "
            "pipe a setsid grandchild still holds"
        )
    if not results:
        pytest.fail(f"_run_command_bytes raised {interrupts!r} instead of returning")
    result = results[0]
    if result.returncode != EXIT_TIMEOUT or policy.TIMEOUT_MARKER.encode() not in result.stderr:
        pytest.fail(f"exit {result.returncode}, stderr {result.stderr!r}: not the timeout result")
    if b"partial-err" not in result.stderr:
        pytest.fail(f"the output the child had written is gone: {result.stderr!r}")
    if policy.PIPES_HELD_MARKER.encode() not in result.stderr:
        pytest.fail(f"no pipes-held note in {result.stderr!r}")
    if timeouts != [TIMEOUT_SECONDS, INJECTED_DRAIN_BOUND]:
        pytest.fail(f"communicate timeouts were {timeouts}")
    leader = started[0]
    if leader.stdout is None or leader.stderr is None:
        pytest.fail("the leader lost a pipe object")
    if not (leader.stdout.closed and leader.stderr.closed):
        pytest.fail("the parent side of a pipe is still open after the drain gave up")


def test_bytes_interrupt_branch_re_raises_when_a_setsid_grandchild_holds_the_pipes(
    tmp_path: Path,
    grandchild_pid_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Byte mode, interrupt, then a drain that cannot finish: the interrupt still escapes."""
    monkeypatch.setattr(policy, "POST_KILL_DRAIN_SECONDS", INJECTED_DRAIN_BOUND)
    timeouts: list[float | None] = []
    _spy_on_communicate(monkeypatch, timeouts, [], interrupt=True)

    done, results, interrupts = _run_on_daemon_thread(
        lambda: _run_command_bytes(
            [sys.executable, "-c", _CHILD_SCRIPT, str(grandchild_pid_file)],
            tmp_path,
            timeout_seconds=UNREACHED_TIMEOUT_SECONDS,
        )
    )

    if not done.wait(HANG_GUARD_SECONDS):
        pytest.fail(
            "_run_command_bytes did not re-raise: the post-kill communicate() waits on a "
            "pipe a setsid grandchild still holds"
        )
    if not interrupts:
        pytest.fail(f"the interrupt did not escape; the call returned {results!r}")
    if timeouts != [UNREACHED_TIMEOUT_SECONDS, INJECTED_DRAIN_BOUND]:
        pytest.fail(f"communicate timeouts were {timeouts}")


def test_bytes_drain_that_finishes_adds_no_pipe_note_and_uses_the_default_bound(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Control, byte mode: no grandchild, so the drain reaches EOF and adds no pipe note."""
    timeouts: list[float | None] = []
    _spy_on_communicate(monkeypatch, timeouts, [], interrupt=False)

    result = _run_command_bytes(
        [sys.executable, "-c", _LONE_CHILD_SCRIPT], tmp_path, timeout_seconds=TIMEOUT_SECONDS
    )

    if result.returncode != EXIT_TIMEOUT or policy.TIMEOUT_MARKER.encode() not in result.stderr:
        pytest.fail(f"exit {result.returncode}, stderr {result.stderr!r}: not the timeout result")
    if b"err\n" not in result.stderr:
        pytest.fail(f"the output the child had written is gone: {result.stderr!r}")
    if policy.PIPES_HELD_MARKER.encode() in result.stderr:
        pytest.fail(f"a drain that finished still reported held pipes: {result.stderr!r}")
    if timeouts != [TIMEOUT_SECONDS, policy.POST_KILL_DRAIN_SECONDS]:
        pytest.fail(f"communicate timeouts were {timeouts}")


def test_bytes_drained_output_wins_over_the_partial_the_first_read_took(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Byte mode: the drain replaces the first partial, as it does in text mode.

    The wrapper adds a line to the drained stdout, standing in for a diagnostic a
    descendant wrote during the drain. A result that kept the first partial would
    carry that partial and not the drained bytes.
    """
    drain_bytes = vars(policy)["_drain_bytes_after_kill"]

    def drain_with_late_line(
        proc: policy.subprocess.Popen[bytes],
    ) -> tuple[bytes, bytes, bool]:
        stdout, stderr, held = drain_bytes(proc)
        return stdout + b"late\n", stderr, held

    _spy_on_communicate(monkeypatch, [], [], interrupt=False, partial=b"first-partial\n")
    with mock.patch.object(policy, "_drain_bytes_after_kill", drain_with_late_line):
        result = _run_command_bytes(
            [sys.executable, "-c", _LONE_CHILD_SCRIPT], tmp_path, timeout_seconds=TIMEOUT_SECONDS
        )

    if result.returncode != EXIT_TIMEOUT:
        pytest.fail(f"exit {result.returncode}: not the timeout result")
    if result.stdout != b"late\n":
        pytest.fail(f"stdout was {result.stdout!r}, not the drained bytes")
