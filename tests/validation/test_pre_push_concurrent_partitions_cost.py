"""How the pre-push pytest partitions stop, checked without a clock (issue #8031).

The children are stand-in objects with fake pids and the group kill is a recorder, so no real
process starts or is signalled. An event decides each result: the child was stopped, or it was
not. A time bound never does. Every check has a negative control that runs the same check
against a copy of the code with one expression changed and expects the check to fail.

The real group kill on a timeout is covered by ``test_run_command_proc_group.py``.
"""

from __future__ import annotations

import itertools
import re
import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation import git_hook_policy, pytest_lanes
from tests.step_mutants import mutant_of
from tests.validation import pre_push_testmon_helpers
from tests.validation.subprocess_runner_helpers import block_group_signals

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

# The fixture is bound to this module's namespace so pytest finds it, and applied below.
default_environment = pre_push_testmon_helpers.default_environment
pytestmark = pytest.mark.usefixtures("default_environment")

_FIRST_PID = 424242
_BUDGET_SECONDS = 300  # large, so a stalled runner cannot spend it before a command starts
_QUICK = "quick.py"
# A lane waits this long for a stop, then returns. It only frees a lane the code never stopped:
# the stop is a recorded event, so the wait ending never changes the result.
_LIVENESS_SECONDS = 30
_CONTROL_LIVENESS_SECONDS = 2  # a control never stops its lane, so it waits for this cap


# The text-mode ``_run_command`` kills the group, then reads what the child left in its pipes.
_TIMEOUT_KILL = (
    "        if _SUPPORTS_PGROUP:\n"
    "            _killpg_safe(proc.pid)\n"
    "        else:\n"
    "            proc.kill()\n"
)
_TIMEOUT_READ = (
    "        stdout_raw, stderr_raw = proc.communicate()\n"
    "        stdout = _timeout_text(error.stdout) or stdout_raw"
)


def _pool_command(root: Path, name: str) -> list[str]:
    """A pool-shaped command (it carries ``-n``), labelled by its script name."""
    return ["python", str(root / name), "-n", "2"]


def _serial_command(root: Path, name: str) -> list[str]:
    return ["python", str(root / name)]


def _arrange(monkeypatch: pytest.MonkeyPatch, commands: list[list[str]]) -> None:
    monkeypatch.setattr(git_hook_policy, "_resolve_pytest_commands", lambda _root: commands)
    monkeypatch.setattr(git_hook_policy, "_suite_budget_seconds", lambda: _BUDGET_SECONDS)
    monkeypatch.setattr(git_hook_policy, "_container_clamped", lambda seconds: seconds)
    monkeypatch.setattr(git_hook_policy, "_visible_cpu_count", lambda: 4)
    monkeypatch.setattr(git_hook_policy, "_SUPPORTS_PGROUP", True)
    block_group_signals(monkeypatch)  # the fake pids below belong to no real group


class _TimedOutChild:
    """A started child that never answers: its first ``communicate`` times out.

    The product passes ``input`` as a keyword too; it goes into ``_kwargs`` and is not read.
    """

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.timeouts: list[float | None] = []

    def communicate(self, timeout: float | None = None, **_kwargs: str | None) -> tuple[str, str]:
        self.timeouts.append(timeout)
        if len(self.timeouts) == 1:
            raise git_hook_policy.subprocess.TimeoutExpired(cmd=["fake"], timeout=timeout or 0.0)
        return "", ""


def _assert_a_timeout_stops_every_partition(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    commands = [_pool_command(tmp_path, "first.py"), _pool_command(tmp_path, "second.py")]
    _arrange(monkeypatch, commands)
    monkeypatch.setattr(git_hook_policy, "_print_process_output", lambda _r: None)
    pids = itertools.count(_FIRST_PID)
    children: list[_TimedOutChild] = []
    kills: list[int] = []

    def start_child() -> _TimedOutChild:
        child = _TimedOutChild(next(pids))
        children.append(child)
        return child

    monkeypatch.setattr("subprocess.Popen", lambda *_args, **_kwargs: start_child())
    monkeypatch.setattr(git_hook_policy, "_killpg_safe", kills.append)

    code = git_hook_policy.run_pytest(tmp_path)
    err = capsys.readouterr().err

    assert code == 3
    started = sorted(child.pid for child in children)
    assert started == [_FIRST_PID, _FIRST_PID + 1], f"{len(children)} children started, not 2"
    assert sorted(kills) == started, f"the timeout stopped {sorted(kills)}, not both of {started}"
    waits = [child.timeouts[0] for child in children]
    assert all(wait is not None and 0 < wait <= _BUDGET_SECONDS for wait in waits), waits
    assert err.count(f"stopped at the {_BUDGET_SECONDS}s budget") == 2
    assert "ERROR: pytest partitions failed: first.py, second.py" in err


def test_a_timeout_stops_every_running_partition_and_names_each(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _assert_a_timeout_stops_every_partition(monkeypatch, tmp_path, capsys)


def test_the_timeout_check_fails_when_the_timed_out_group_is_not_killed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative control: the same check on a copy of ``_run_command`` that sends no kill."""
    no_kill = mutant_of(
        git_hook_policy, "_run_command", _TIMEOUT_KILL + _TIMEOUT_READ, _TIMEOUT_READ
    )
    monkeypatch.setattr(git_hook_policy, "_run_command", no_kill)
    message = f"the timeout stopped [], not both of [{_FIRST_PID}, {_FIRST_PID + 1}]"
    with pytest.raises(AssertionError, match=re.escape(message)):
        _assert_a_timeout_stops_every_partition(monkeypatch, tmp_path, capsys)


class _Child:
    """A started child for the stop logic: it never exits on its own, and has no real pid.

    It has no ``kill``. With group kills on the run must not call it, and a missing method
    fails that run with an ``AttributeError``.
    """

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self._returncode: int | None = None

    def poll(self) -> int | None:
        return self._returncode


class _InterruptedRun:
    """A fake pytest run: each slow command starts a child, then waits until a stop is recorded.

    ``record_kill`` stands in for the group kill and ends the wait. ``interrupt`` raises the
    interrupt once a slow child is running.
    """

    def __init__(self, liveness_seconds: float) -> None:
        self.started: list[str] = []
        self.kills: list[int] = []
        self.unstopped: list[str] = []
        self._liveness_seconds = liveness_seconds
        self._pids = itertools.count(_FIRST_PID)
        self._stopped = threading.Event()
        self._running = threading.Event()

    def record_kill(self, pid: int) -> None:
        self.kills.append(pid)
        self._stopped.set()

    def interrupt(self, _result: SimpleNamespace) -> None:
        self._running.wait(self._liveness_seconds)
        raise KeyboardInterrupt

    def run_command(
        self,
        command: list[str],
        root: Path,
        *,
        on_start: Callable[[_Child], None] | None = None,
        **_kwargs: Mapping[str, str] | float,
    ) -> SimpleNamespace:
        label = pytest_lanes.partition_label(command, root)
        self.started.append(label)
        if label != _QUICK and on_start is not None:
            on_start(_Child(next(self._pids)))
            self._running.set()
            if not self._stopped.wait(self._liveness_seconds):
                self.unstopped.append(label)
        return SimpleNamespace(args=command, returncode=0, stdout="", stderr="")

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(git_hook_policy, "_run_command", self.run_command)
        monkeypatch.setattr(git_hook_policy, "_killpg_safe", self.record_kill)
        monkeypatch.setattr(git_hook_policy, "_print_process_output", self.interrupt)


def _assert_an_interrupt_stops_the_children(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, liveness_seconds: float
) -> None:
    _arrange(
        monkeypatch,
        [_pool_command(tmp_path, _QUICK), _pool_command(tmp_path, "slow.py")],
    )
    run = _InterruptedRun(liveness_seconds)
    run.install(monkeypatch)

    with pytest.raises(KeyboardInterrupt):
        git_hook_policy.run_pytest(tmp_path)

    assert run.kills == [_FIRST_PID], f"the interrupt stopped {run.kills}, not the slow child"
    assert not run.unstopped, f"{run.unstopped} was freed by the wait cap, not by a stop"


def test_an_interrupt_stops_the_children_it_started(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _assert_an_interrupt_stops_the_children(monkeypatch, tmp_path, _LIVENESS_SECONDS)


def test_the_stop_check_fails_when_the_interrupt_does_not_stop_the_children(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: the same check on a ``run_lanes`` copy that never calls ``stop_all``."""
    no_stop = mutant_of(pytest_lanes, "run_lanes", "            stop_all()\n", "            pass\n")
    monkeypatch.setattr(pytest_lanes, "run_lanes", no_stop)
    with pytest.raises(
        AssertionError, match=re.escape("the interrupt stopped [], not the slow child")
    ):
        _assert_an_interrupt_stops_the_children(monkeypatch, tmp_path, _CONTROL_LIVENESS_SECONDS)


def _assert_an_interrupt_starts_no_second_serial_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _arrange(
        monkeypatch,
        [
            _pool_command(tmp_path, _QUICK),
            _serial_command(tmp_path, "first.py"),
            _serial_command(tmp_path, "second.py"),
        ],
    )
    run = _InterruptedRun(_LIVENESS_SECONDS)
    run.install(monkeypatch)

    with pytest.raises(KeyboardInterrupt):
        git_hook_policy.run_pytest(tmp_path)

    assert "second.py" not in run.started, f"the lane started {run.started} after the interrupt"
    assert run.kills == [_FIRST_PID], f"the interrupt stopped {run.kills}, not the first command"


def test_an_interrupt_during_the_first_serial_command_starts_no_second_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _assert_an_interrupt_starts_no_second_serial_command(monkeypatch, tmp_path)


def test_the_cancel_check_fails_when_the_lane_ignores_the_interrupt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: the same check on a ``run_lane`` copy that never reads ``cancel``."""
    ignores_cancel = mutant_of(
        pytest_lanes,
        "run_lane",
        "if remaining <= 0 or cancel.is_set():",
        "if remaining <= 0:",
    )
    monkeypatch.setattr(pytest_lanes, "run_lane", ignores_cancel)
    # The start order of the quick and first commands is a thread race, so the list is a pattern.
    shape = r"the lane started \[.*'second\.py'.*\] after the interrupt"
    with pytest.raises(AssertionError, match=shape):
        _assert_an_interrupt_starts_no_second_serial_command(monkeypatch, tmp_path)
