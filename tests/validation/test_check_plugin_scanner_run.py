"""Guards for the scanner gate's subprocess boundary and time budget.

Split from ``test_check_plugin_scanner_score.py``, which covers the gate's
verdicts. These tests start real child processes.

Coverage:

- positive: ``_run`` returns a child's output; the shared budget caps each
  step and, with the post-kill drain added, ends within three minutes.
- negative: a spent budget is an external error (exit 3); a timeout kills the
  child's whole process group, grandchildren included.
- edge: a group that exits between the timeout and the kill is tolerated; a
  descendant that left the group (``setsid``) cannot hold the gate past the
  bounded drain.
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

from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType
    from typing import Self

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


class _EscapedChildPopen:
    """A started child whose pipes stay open, so every ``communicate`` call times out.

    That is what a descendant in its own session does: the group kill cannot reach it.
    """

    pid = 424242  # no such process is signalled: ``os.killpg`` is replaced before this is used

    def __init__(self) -> None:
        self.timeouts: list[float | None] = []

    def communicate(self, timeout: float | None = None) -> tuple[bytes, bytes]:
        self.timeouts.append(timeout)
        raise subprocess.TimeoutExpired(cmd=["fake"], timeout=timeout or 0.0)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        """Nothing to close: the fake owns no pipes."""


def _assert_the_drain_after_the_kill_is_bounded(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    run: Callable[[list[str], Path, float], subprocess.CompletedProcess[bytes]],
) -> None:
    child = _EscapedChildPopen()
    kills: list[tuple[int, int]] = []
    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: child)
    monkeypatch.setattr(gate.os, "killpg", lambda pid, sig: kills.append((pid, sig)))

    with pytest.raises(subprocess.TimeoutExpired):
        run(["fake"], tmp_path, 1)

    assert kills == [(child.pid, signal.SIGKILL)], "the timeout sent no group kill"
    assert child.timeouts == [1, gate.DRAIN_SECONDS], (
        f"the waits were {child.timeouts}, not the timeout then the {gate.DRAIN_SECONDS}s drain"
    )


@_POSIX_ONLY
def test_run_timeout_does_not_wait_on_a_child_that_left_the_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A descendant in its own session keeps the pipes open; the kill cannot reach it."""
    _assert_the_drain_after_the_kill_is_bounded(monkeypatch, tmp_path, gate._run)


@_POSIX_ONLY
def test_the_drain_check_fails_when_the_drain_has_no_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check on a copy whose drain waits for the pipes to close."""
    unbounded = mutant_of(
        gate, "_run", "proc.communicate(timeout=DRAIN_SECONDS)", "proc.communicate()"
    )
    message = "the waits were [1, None], not the timeout then the 5s drain"
    with pytest.raises(AssertionError, match=re.escape(message)):
        _assert_the_drain_after_the_kill_is_bounded(monkeypatch, tmp_path, unbounded)
