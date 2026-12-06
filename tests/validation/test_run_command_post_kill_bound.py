"""Tests for the post-kill drain bound in ``_run_command`` (issue #8046).

``_run_command`` kills the child's process group on timeout, then reads the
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

import os
import signal
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest import mock

import pytest

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.validation import git_hook_policy as policy

pytestmark = pytest.mark.skipif(
    not hasattr(os, "killpg"), reason="POSIX-only: needs setsid and killpg"
)

# The bound the tests inject. A recorded call proves the code used it.
INJECTED_DRAIN_BOUND = 0.2

# Clock kept: the only way to tell "returned" from "hung forever" is a deadline
# on the wait. No count or recorded call can show that a blocked read ended. The
# value is a hang guard, never an assert on how long the call took: the injected
# bound is 0.2 s, so a pass needs only that the thread finished before this
# ceiling. Old code never finishes, so the guard is what makes the negative
# control fail instead of hang.
HANG_GUARD_SECONDS = 30.0

# Leader forks a grandchild that leaves the group with setsid, records its pid,
# and sleeps while holding the inherited stdout and stderr. The leader waits for
# the grandchild to be ready, prints "ready" on stdout, writes a partial line on
# stderr, and sleeps. The grandchild is outside the group `_killpg_safe` kills.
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


@pytest.fixture
def grandchild_pid_file(tmp_path: Path) -> Iterator[Path]:
    """Yield the file the grandchild writes its pid to, then kill that grandchild."""
    pid_file = tmp_path / "grandchild.pid"
    yield pid_file
    if pid_file.exists():
        try:
            os.kill(int(pid_file.read_text()), signal.SIGKILL)
        except (OSError, ValueError):
            pass


def _recording_on_start(
    communicate_timeouts: list[float | None],
    *,
    interrupt_first_call: bool,
    started: list[subprocess.Popen[str]] | None = None,
) -> Callable[[subprocess.Popen[str]], None]:
    """Build an ``on_start`` that waits for the grandchild, then records ``communicate``.

    The leader prints "ready" only after the grandchild holds the pipes and after
    its stderr line is flushed, so the kill always lands with the grandchild
    already outside the group and the stderr line already in the pipe. Reading
    the one stdout line here leaves the stderr line for the drain to return.
    """

    def on_start(proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        line = proc.stdout.readline()
        if line != "ready\n":
            # `on_start` runs outside `_run_command`'s try block, so nothing else
            # would stop the leader: end its group before the assert fires.
            os.killpg(proc.pid, signal.SIGKILL)
            pytest.fail(f"leader did not report ready, read {line!r}")
        if started is not None:
            started.append(proc)
        real_communicate = proc.communicate

        def communicate(*args: object, **kwargs: object) -> tuple[str, str]:
            communicate_timeouts.append(kwargs.get("timeout"))  # type: ignore[arg-type]
            if interrupt_first_call and len(communicate_timeouts) == 1:
                raise KeyboardInterrupt
            return real_communicate(*args, **kwargs)  # type: ignore[arg-type]

        proc.communicate = communicate  # type: ignore[method-assign]

    return on_start


def _run_on_daemon_thread(
    call: Callable[[], object],
) -> tuple[threading.Event, dict[str, object]]:
    """Run ``call`` on a daemon thread and return its done event and outcome."""
    done = threading.Event()
    outcome: dict[str, object] = {}

    def target() -> None:
        try:
            outcome["result"] = call()
        except BaseException as error:  # the test reads the error
            outcome["error"] = error
        finally:
            done.set()

    threading.Thread(target=target, daemon=True).start()
    return done, outcome


def test_timeout_branch_returns_exit_3_when_a_setsid_grandchild_holds_the_pipes(
    tmp_path: Path,
    grandchild_pid_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Timeout, then a drain that cannot finish: exit 3 with the output so far."""
    monkeypatch.setattr(policy, "POST_KILL_DRAIN_SECONDS", INJECTED_DRAIN_BOUND)
    communicate_timeouts: list[float | None] = []
    started: list[subprocess.Popen[str]] = []
    on_start = _recording_on_start(
        communicate_timeouts, interrupt_first_call=False, started=started
    )

    done, outcome = _run_on_daemon_thread(
        lambda: policy._run_command(
            [sys.executable, "-c", _CHILD_SCRIPT, str(grandchild_pid_file)],
            tmp_path,
            timeout_seconds=0.5,
            on_start=on_start,
        )
    )

    assert done.wait(HANG_GUARD_SECONDS), (
        "_run_command did not return: the post-kill communicate() waits on a "
        "pipe a setsid grandchild still holds"
    )
    assert "error" not in outcome, outcome.get("error")
    result = outcome["result"]
    assert isinstance(result, subprocess.CompletedProcess)
    assert result.returncode == 3
    assert policy._timed_out(result)
    assert "partial-err" in result.stderr
    assert policy.PIPES_HELD_MARKER in result.stderr
    assert communicate_timeouts == [0.5, INJECTED_DRAIN_BOUND]
    # The parent side of both pipes is released, so the hook keeps no descriptor open.
    assert started[0].stdout is not None and started[0].stdout.closed
    assert started[0].stderr is not None and started[0].stderr.closed


def test_interrupt_branch_re_raises_when_a_setsid_grandchild_holds_the_pipes(
    tmp_path: Path,
    grandchild_pid_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An interrupt, then a drain that cannot finish: the interrupt still escapes."""
    monkeypatch.setattr(policy, "POST_KILL_DRAIN_SECONDS", INJECTED_DRAIN_BOUND)
    communicate_timeouts: list[float | None] = []
    on_start = _recording_on_start(communicate_timeouts, interrupt_first_call=True)

    done, outcome = _run_on_daemon_thread(
        lambda: policy._run_command(
            [sys.executable, "-c", _CHILD_SCRIPT, str(grandchild_pid_file)],
            tmp_path,
            timeout_seconds=60,
            on_start=on_start,
        )
    )

    assert done.wait(HANG_GUARD_SECONDS), (
        "_run_command did not re-raise: the post-kill communicate() waits on a "
        "pipe a setsid grandchild still holds"
    )
    assert isinstance(outcome.get("error"), KeyboardInterrupt)
    assert communicate_timeouts == [60, INJECTED_DRAIN_BOUND]


def test_a_drain_that_finishes_adds_no_pipe_note_and_uses_the_default_bound(
    tmp_path: Path,
) -> None:
    """Control: no grandchild, so the drain reaches EOF and adds no pipe note."""
    script = (
        "import sys, time\n"
        "sys.stderr.write('err\\n'); sys.stderr.flush()\n"
        "sys.stdout.write('ready\\n'); sys.stdout.flush()\n"
        "time.sleep(120)\n"
    )
    communicate_timeouts: list[float | None] = []
    on_start = _recording_on_start(communicate_timeouts, interrupt_first_call=False)

    result = policy._run_command(
        [sys.executable, "-c", script],
        tmp_path,
        timeout_seconds=0.5,
        on_start=on_start,
    )

    assert result.returncode == 3
    assert policy._timed_out(result)
    assert "err\n" in result.stderr
    assert policy.PIPES_HELD_MARKER not in result.stderr
    assert communicate_timeouts == [0.5, policy.POST_KILL_DRAIN_SECONDS]


def test_the_drained_output_wins_over_the_partial_the_first_read_took(
    tmp_path: Path,
) -> None:
    """The drain returns everything the child wrote, so it replaces the first partial.

    The wrapper adds a line to the drained stdout, standing in for a diagnostic a
    descendant wrote during the drain. A result that kept the shorter first
    partial would not carry it.
    """
    script = (
        "import sys, time\n"
        "sys.stdout.write('head\\n'); sys.stdout.flush()\n"
        "sys.stderr.write('ready\\n'); sys.stderr.flush()\n"
        "time.sleep(120)\n"
    )
    real_drain = policy._drain_after_kill

    def drain_with_late_line(proc: subprocess.Popen[str]) -> tuple[str, str, bool]:
        stdout, stderr, held = real_drain(proc)
        return stdout + "late\n", stderr, held

    def on_start(proc: subprocess.Popen[str]) -> None:
        assert proc.stderr is not None
        line = proc.stderr.readline()
        if line != "ready\n":
            os.killpg(proc.pid, signal.SIGKILL)
            pytest.fail(f"child did not report ready, read {line!r}")

    with mock.patch.object(policy, "_drain_after_kill", drain_with_late_line):
        result = policy._run_command(
            [sys.executable, "-c", script],
            tmp_path,
            timeout_seconds=0.5,
            on_start=on_start,
        )

    assert result.returncode == 3
    assert result.stdout == "head\nlate\n"
