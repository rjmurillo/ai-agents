"""How the pre-push pytest partitions stop, checked without a clock (issue #8031).

The children are stand-in objects with fake pids and the group kill is a recorder, so no real
process starts or is signalled. An event decides each result: the child was stopped, or it was
not. A time bound never does. Every check has a negative control that runs the same check
against a copy of the code with one expression changed and expects the check to fail. Every
control has an unchanged-copy test beside it, so the check is known to fail only because of
the change: a copy runs in its own globals, and a recorder on the real module never reaches it.

A real child that dies on a timeout is checked by
``test_one_timing_out_partition_is_the_only_one_named``, in the sibling partitions file.
"""

from __future__ import annotations

import itertools
import re
import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.validation import git_hook_policy, pytest_lanes
from tests.step_mutants import function_mutant_of
from tests.validation import pre_push_testmon_helpers
from tests.validation.pre_push_testmon_helpers import FakeChild, arrange_pytest_run
from tests.validation.subprocess_runner_helpers import block_group_signals, pin_in_rebuilt
from tests.validation.subprocess_runner_timeout_helpers import _TimedOutPopen

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path
    from types import FunctionType

# The fixture is bound to this module's namespace so pytest finds it, and applied below.
default_environment = pre_push_testmon_helpers.default_environment
pytestmark = pytest.mark.usefixtures("default_environment")

_FIRST_PID = 424242
_BUDGET_SECONDS = 300  # large, so a stalled runner cannot spend it before a command starts
_QUICK = "quick.py"
# A lane waits this long for a stop, then returns. It only frees a lane the code never stopped,
# so a failing run ends. Only the recorded kills decide the result.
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
    "        stdout_raw, stderr_raw, pipes_held = _drain_after_kill(proc)\n"
    "        # The drain holds everything the child wrote, including what the first\n"
    "        # read took, so it wins over the earlier partial (same order as\n"
    "        # `subprocess_runner._reap_timed_out`).\n"
    "        stdout = stdout_raw or _timeout_text(error.stdout)"
)
_TIMEOUT_ANCHOR = _TIMEOUT_KILL + _TIMEOUT_READ
_STOP_ANCHOR = "            stop_all()\n"
_CANCEL_ANCHOR = "if remaining <= 0 or cancel.is_set():"


def _pool_command(root: Path, name: str) -> list[str]:
    """A pool-shaped command (it carries ``-n``), labelled by its script name."""
    return ["python", str(root / name), "-n", "2"]


def _serial_command(root: Path, name: str) -> list[str]:
    return ["python", str(root / name)]


def _arrange(monkeypatch: pytest.MonkeyPatch, commands: list[list[str]]) -> None:
    arrange_pytest_run(monkeypatch, commands, _BUDGET_SECONDS)
    monkeypatch.setattr(git_hook_policy, "_SUPPORTS_PGROUP", True)
    block_group_signals(monkeypatch)  # the fake pids below belong to no real group


def _timeout_copy(replacement: str) -> FunctionType:
    return function_mutant_of(git_hook_policy, "_run_command", _TIMEOUT_ANCHOR, replacement)


def _assert_a_timeout_stops_every_partition(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    run_command_copy: FunctionType | None = None,
) -> None:
    commands = [_pool_command(tmp_path, "first.py"), _pool_command(tmp_path, "second.py")]
    _arrange(monkeypatch, commands)
    monkeypatch.setattr(git_hook_policy, "_print_process_output", lambda _r: None)
    pids = itertools.count(_FIRST_PID)
    children: list[_TimedOutPopen] = []
    kills: list[int] = []

    def start_child() -> _TimedOutPopen:
        child = _TimedOutPopen(None, None, pid=next(pids))
        children.append(child)
        return child

    monkeypatch.setattr("subprocess.Popen", lambda *_args, **_kwargs: start_child())
    monkeypatch.setattr(git_hook_policy, "_killpg_safe", kills.append)
    if run_command_copy is not None:
        # The copy calls its own ``_killpg_safe``, so the recorder goes into its globals.
        monkeypatch.setattr(git_hook_policy, "_run_command", run_command_copy)
        pin_in_rebuilt(
            monkeypatch,
            run_command_copy,
            _killpg_safe=kills.append,
            _SUPPORTS_PGROUP=True,
            _container_clamped=lambda seconds: seconds,
        )

    code = git_hook_policy.run_pytest(tmp_path)
    err = capsys.readouterr().err

    assert code == 3
    started = sorted(child.pid for child in children)
    assert started == [_FIRST_PID, _FIRST_PID + 1], f"{len(children)} children started, not 2"
    assert sorted(kills) == started, f"the timeout stopped {sorted(kills)}, not both of {started}"
    waits = [child.timeouts[0] for child in children]
    assert all(isinstance(wait, float | int) and 0 < wait <= _BUDGET_SECONDS for wait in waits), (
        waits
    )
    assert err.count(f"stopped at the {_BUDGET_SECONDS}s budget") == 2
    assert "ERROR: pytest partitions failed: first.py, second.py" in err


def test_a_timeout_stops_every_running_partition_and_names_each(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _assert_a_timeout_stops_every_partition(monkeypatch, tmp_path, capsys)


def test_the_timeout_check_passes_on_an_unchanged_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Identity control: the anchor replaced by itself must pass the check the mutation fails."""
    unchanged = _timeout_copy(_TIMEOUT_ANCHOR)
    _assert_a_timeout_stops_every_partition(monkeypatch, tmp_path, capsys, unchanged)


def test_the_timeout_check_fails_when_the_timed_out_group_is_not_killed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative control: the same check on a copy of ``_run_command`` that sends no kill."""
    no_kill = _timeout_copy(_TIMEOUT_READ)
    message = f"the timeout stopped [], not both of [{_FIRST_PID}, {_FIRST_PID + 1}]"
    with pytest.raises(AssertionError, match=re.escape(message)):
        _assert_a_timeout_stops_every_partition(monkeypatch, tmp_path, capsys, no_kill)


class _InterruptedRun:
    """A fake pytest run: each slow command starts a child, then waits until a stop is recorded.

    ``record_kill`` stands in for the group kill and ends the wait. ``interrupt`` raises the
    interrupt once a slow child is running.
    """

    def __init__(self, liveness_seconds: float) -> None:
        self._started: list[str] = []
        self._kills: list[int] = []
        self._children: list[FakeChild] = []
        self._liveness_seconds = liveness_seconds
        self._pids = itertools.count(_FIRST_PID)
        self._stopped = threading.Event()
        self._running = threading.Event()

    @property
    def started(self) -> tuple[str, ...]:
        return tuple(self._started)

    @property
    def kills(self) -> tuple[int, ...]:
        return tuple(self._kills)

    @property
    def killed_directly(self) -> tuple[int, ...]:
        """The pids of children the run stopped itself instead of through their group."""
        return tuple(child.pid for child in self._children if child.killed)

    def record_kill(self, pid: int) -> None:
        self._kills.append(pid)
        self._stopped.set()

    def interrupt(self, _result: SimpleNamespace) -> None:
        self._running.wait(self._liveness_seconds)
        raise KeyboardInterrupt

    def run_command(
        self,
        command: list[str],
        root: Path,
        *,
        on_start: Callable[[FakeChild], None] | None = None,
        **_kwargs: Mapping[str, str] | float,
    ) -> SimpleNamespace:
        label = pytest_lanes.partition_label(command, root)
        self._started.append(label)
        if label != _QUICK and on_start is not None:
            child = FakeChild(next(self._pids))
            self._children.append(child)
            on_start(child)
            self._running.set()
            self._stopped.wait(self._liveness_seconds)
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

    assert run.kills == (_FIRST_PID,), f"the interrupt stopped {run.kills}, not the slow child"
    assert not run.killed_directly, f"{run.killed_directly} was killed, not its group"


def test_an_interrupt_stops_the_children_it_started(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _assert_an_interrupt_stops_the_children(monkeypatch, tmp_path, _LIVENESS_SECONDS)


def test_the_stop_check_passes_on_an_unchanged_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Identity control: ``run_lanes`` rebuilt from itself must pass the check."""
    unchanged = function_mutant_of(pytest_lanes, "run_lanes", _STOP_ANCHOR, _STOP_ANCHOR)
    monkeypatch.setattr(pytest_lanes, "run_lanes", unchanged)
    _assert_an_interrupt_stops_the_children(monkeypatch, tmp_path, _LIVENESS_SECONDS)


def test_the_stop_check_fails_when_the_interrupt_does_not_stop_the_children(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: the same check on a ``run_lanes`` copy that never calls ``stop_all``."""
    no_stop = function_mutant_of(pytest_lanes, "run_lanes", _STOP_ANCHOR, "            pass\n")
    monkeypatch.setattr(pytest_lanes, "run_lanes", no_stop)
    with pytest.raises(AssertionError, match=re.escape("the interrupt stopped (), not the slow")):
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
    assert run.kills == (_FIRST_PID,), f"the interrupt stopped {run.kills}, not the first command"


def test_an_interrupt_during_the_first_serial_command_starts_no_second_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _assert_an_interrupt_starts_no_second_serial_command(monkeypatch, tmp_path)


def test_the_cancel_check_passes_on_an_unchanged_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Identity control: ``run_lane`` rebuilt from itself must pass the check."""
    unchanged = function_mutant_of(pytest_lanes, "run_lane", _CANCEL_ANCHOR, _CANCEL_ANCHOR)
    monkeypatch.setattr(pytest_lanes, "run_lane", unchanged)
    _assert_an_interrupt_starts_no_second_serial_command(monkeypatch, tmp_path)


def test_the_cancel_check_fails_when_the_lane_ignores_the_interrupt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Negative control: the same check on a ``run_lane`` copy that never reads ``cancel``."""
    ignores_cancel = function_mutant_of(
        pytest_lanes, "run_lane", _CANCEL_ANCHOR, "if remaining <= 0:"
    )
    monkeypatch.setattr(pytest_lanes, "run_lane", ignores_cancel)
    # The start order of the quick and first commands is a thread race, so the list is a pattern.
    shape = r"the lane started \(.*'second\.py'.*\) after the interrupt"
    with pytest.raises(AssertionError, match=shape):
        _assert_an_interrupt_starts_no_second_serial_command(monkeypatch, tmp_path)
