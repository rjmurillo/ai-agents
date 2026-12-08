"""Guards for the scanner gate's subprocess boundary and time budget.

Split from ``test_check_plugin_scanner_score.py``, which covers the gate's
verdicts. Three of these tests start real child processes. The drain check uses a fake child
and a recorded group kill, so it starts and signals nothing.

Coverage:

- positive: ``_run`` returns a child's output; the shared budget caps each
  step and, with the post-kill drain added, ends within three minutes.
- negative: a spent budget is an external error (exit 3); a timeout kills the
  child's whole process group, grandchildren included.
- edge: a group that exits between the timeout and the kill is tolerated; a
  descendant that left the group (``setsid``) cannot hold the gate past the
  bounded drain (a fake child stands in for that descendant).
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.step_mutants import function_mutant_of
from tests.validation.subprocess_runner_timeout_helpers import _TimedOutPopen

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]

_VALIDATION_DIR = REPO_ROOT / "scripts" / "validation"
if str(_VALIDATION_DIR) not in sys.path:
    sys.path.insert(0, str(_VALIDATION_DIR))

import check_plugin_scanner_score as gate

_POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="process groups are POSIX")


def _spawner(pid_file: Path) -> str:
    """A child that starts a 60s grandchild, records its pid, then sleeps."""
    return (
        "import subprocess, sys, time\n"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
        "time.sleep(60)\n"
    )


def _is_gone(pid: int) -> bool:
    """True when ``pid`` no longer exists or is a zombie awaiting its reaper."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as stat:
            return stat.read().split()[2] == "Z"
    except (FileNotFoundError, ProcessLookupError):
        # The process vanished between open and read: ESRCH, not ENOENT.
        return True


def _kill_quietly(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def test_spent_budget_is_external_error() -> None:
    deadline = gate.Deadline(0)
    with pytest.raises(gate.GateError) as exc:
        deadline.remaining()
    assert exc.value.exit_code == 3


def test_budget_caps_each_step() -> None:
    assert gate.Deadline(100).remaining(gate.GIT_TIMEOUT_SECONDS) == gate.GIT_TIMEOUT_SECONDS
    assert gate.Deadline(5).remaining(gate.GIT_TIMEOUT_SECONDS) <= 5


def test_budget_ends_within_three_minutes() -> None:
    """An on-demand run reports its own timeout within the old 3m hook bound.

    The pre-push job was removed on 2026-11-27 (ADR-104); the bound stays so a
    developer running the script by hand never waits longer than the hook did.
    """
    assert gate.TOTAL_BUDGET_SECONDS + gate.DRAIN_SECONDS < 180


def test_run_returns_output(tmp_path: Path) -> None:
    result = gate._run([sys.executable, "-c", "print('hi')"], tmp_path, 30)
    assert result.returncode == 0
    assert result.stdout.strip() == b"hi"


@_POSIX_ONLY
def test_run_timeout_kills_the_whole_process_group(tmp_path: Path) -> None:
    """A grandchild (the scanner under uv) must not outlive the timeout."""
    pid_file = tmp_path / "grandchild.pid"
    with pytest.raises(subprocess.TimeoutExpired):
        gate._run([sys.executable, "-c", _spawner(pid_file)], tmp_path, 2)
    grandchild = int(pid_file.read_text(encoding="utf-8"))
    for _ in range(50):
        if _is_gone(grandchild):
            break
        time.sleep(0.1)
    else:
        _kill_quietly(grandchild)
        pytest.fail(f"grandchild {grandchild} survived the timeout")


@_POSIX_ONLY
def test_run_timeout_tolerates_a_group_that_already_exited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def gone(_pid: int, _sig: int) -> None:
        raise ProcessLookupError

    monkeypatch.setattr(gate.os, "killpg", gone)
    with pytest.raises(subprocess.TimeoutExpired):
        gate._run([sys.executable, "-c", "import time; time.sleep(0.5)"], tmp_path, 0.1)


_ESCAPED_PID = 424242  # above 1, so the group kill runs; ``os.killpg`` is recorded, not called
_DRAIN_ANCHOR = "proc.communicate(timeout=DRAIN_SECONDS)"


def _assert_the_drain_after_the_kill_is_bounded(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    run: Callable[[list[str], Path, float], subprocess.CompletedProcess[bytes]],
) -> None:
    # A descendant in its own session keeps the pipes open, so every read times out.
    child = _TimedOutPopen(None, None, drained=None, pid=_ESCAPED_PID)
    monkeypatch.setattr(gate.os, "killpg", child.signal_group)
    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: child)

    with pytest.raises(subprocess.TimeoutExpired):
        run(["fake"], tmp_path, 1)

    expected = (
        ("read", 1),
        ("killpg", _ESCAPED_PID, signal.SIGKILL),
        ("read", gate.DRAIN_SECONDS),
    )
    assert child.events == expected, (
        f"the child saw {child.events}, not a read, the group kill, then a "
        f"{gate.DRAIN_SECONDS}s drain"
    )


@_POSIX_ONLY
def test_run_timeout_does_not_wait_on_a_child_that_left_the_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A descendant in its own session keeps the pipes open; the kill cannot reach it."""
    _assert_the_drain_after_the_kill_is_bounded(monkeypatch, tmp_path, gate._run)


@_POSIX_ONLY
def test_the_drain_check_passes_on_an_unchanged_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Identity control: ``_run`` rebuilt from itself must pass the check the mutation fails."""
    unchanged = function_mutant_of(gate, "_run", _DRAIN_ANCHOR, _DRAIN_ANCHOR)
    _assert_the_drain_after_the_kill_is_bounded(monkeypatch, tmp_path, unchanged)


@_POSIX_ONLY
def test_the_drain_check_fails_when_the_drain_has_no_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check on a copy whose drain waits for the pipes to close."""
    unbounded = function_mutant_of(gate, "_run", _DRAIN_ANCHOR, "proc.communicate()")
    message = f"('read', None)), not a read, the group kill, then a {gate.DRAIN_SECONDS}s drain"
    with pytest.raises(AssertionError, match=re.escape(message)):
        _assert_the_drain_after_the_kill_is_bounded(monkeypatch, tmp_path, unbounded)
