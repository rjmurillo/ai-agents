"""Wait bounds of the skillopt task runner (issue #8031).

Three tests once read a clock around a real task process. A loaded runner can stretch that clock
with correct code. This file runs `_wait` against a task that never exits and a clock that moves
only when the code sleeps, so it counts what the loop does: when it stops, what it kills, and
what it reaps. The fake task never spawns, and it has no pid, so a missed patch fails on the
missing attribute and signals nobody.
"""

from __future__ import annotations

import importlib
import tempfile
import types
from types import SimpleNamespace
from typing import NamedTuple

import pytest

from tests.require_support import require
from tests.step_mutants import mutant_of

runner = importlib.import_module("_skillopt_runner")

_TIMEOUT = 0.5
_REAP_SECONDS = 5
_GROUP_KILL = (
    "    # Kill any process the task left in its group, then reap the leader.\n"
    "    _kill_tree(proc)\n"
)


class _Clock:
    """A clock that moves only when the code under test sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class _RunningTask:
    """A task that never exits. It records each wait call."""

    def __init__(self) -> None:
        self.waits: list[float | None] = []

    def wait(self, timeout: float | None = None) -> int:
        self.waits.append(timeout)
        return -9


class _Waited(NamedTuple):
    state: str
    clock: _Clock
    killed: list[_RunningTask]
    task: _RunningTask


def _wait_on_a_task_that_never_exits(
    wait: types.FunctionType, timeout: float, written: int, monkeypatch: pytest.MonkeyPatch
) -> _Waited:
    scope = wait.__globals__
    clock = _Clock()
    task = _RunningTask()
    killed: list[_RunningTask] = []
    monkeypatch.setitem(
        scope, "time", SimpleNamespace(monotonic=clock.monotonic, sleep=clock.sleep)
    )
    monkeypatch.setitem(scope, "_has_exited", lambda _task: False)
    monkeypatch.setitem(scope, "_kill_tree", killed.append)
    with tempfile.TemporaryFile() as captured:
        captured.write(b"x" * written)
        captured.flush()
        state = wait(task, timeout, captured)
    return _Waited(state, clock, killed, task)


def _rebuilt_wait(old: str, new: str) -> types.FunctionType:
    rebuilt = mutant_of(runner, "_wait", old, new)
    if not isinstance(rebuilt, types.FunctionType):
        pytest.fail("_wait is not a function in the rebuilt source")
    return rebuilt


def _assert_the_wait_stops_at_the_timeout(
    wait: types.FunctionType, monkeypatch: pytest.MonkeyPatch
) -> None:
    waited = _wait_on_a_task_that_never_exits(wait, _TIMEOUT, 0, monkeypatch)

    longest_sleep = max(waited.clock.sleeps)
    require(waited.state == "timeout", f"the wait ended as {waited.state!r}, expected 'timeout'")
    require(
        _TIMEOUT <= waited.clock.now < _TIMEOUT + longest_sleep,
        f"the wait ended at {waited.clock.now} fake seconds, expected from {_TIMEOUT} "
        f"to under {_TIMEOUT + longest_sleep} (timeout plus the longest sleep)",
    )


def _assert_a_timeout_kills_the_group_and_reaps_the_leader(
    wait: types.FunctionType, monkeypatch: pytest.MonkeyPatch
) -> None:
    waited = _wait_on_a_task_that_never_exits(wait, _TIMEOUT, 0, monkeypatch)

    require(
        waited.killed == [waited.task],
        f"the group kill ran {len(waited.killed)} times, expected once",
    )
    require(
        waited.task.waits == [_REAP_SECONDS],
        f"the leader was reaped with waits {waited.task.waits}, expected [{_REAP_SECONDS}]",
    )


def _assert_oversize_output_ends_the_wait_before_any_sleep(
    wait: types.FunctionType, monkeypatch: pytest.MonkeyPatch
) -> None:
    cap = wait.__globals__["MAX_STDOUT_BYTES"]
    waited = _wait_on_a_task_that_never_exits(wait, 60, cap + 1, monkeypatch)

    require(waited.state == "oversize", f"the wait ended as {waited.state!r}, expected 'oversize'")
    require(not waited.clock.sleeps, f"the wait slept {len(waited.clock.sleeps)} times first")
    require(
        waited.killed == [waited.task],
        f"the group kill ran {len(waited.killed)} times, expected once",
    )


def test_a_task_that_never_exits_is_stopped_at_its_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    _assert_the_wait_stops_at_the_timeout(vars(runner)["_wait"], monkeypatch)


def test_the_timeout_check_fails_when_the_deadline_is_one_hundred_times_longer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a copy whose deadline is far past the timeout."""
    late = _rebuilt_wait(
        "deadline = time.monotonic() + timeout", "deadline = time.monotonic() + timeout * 100"
    )

    with pytest.raises(AssertionError, match="the wait ended at"):
        _assert_the_wait_stops_at_the_timeout(late, monkeypatch)


def test_a_timed_out_task_has_its_group_killed_and_its_leader_reaped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_a_timeout_kills_the_group_and_reaps_the_leader(vars(runner)["_wait"], monkeypatch)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (_GROUP_KILL, "", "the group kill ran"),
        ("proc.wait(timeout=5)", "pass", "the leader was reaped"),
    ],
    ids=["no-group-kill", "no-reap"],
)
def test_the_kill_check_fails_when_the_wait_skips_the_kill_or_the_reap(
    monkeypatch: pytest.MonkeyPatch, old: str, new: str, message: str
) -> None:
    """Negative control: the same check on a copy that skips the kill or the reap."""
    broken = _rebuilt_wait(old, new)

    with pytest.raises(AssertionError, match=message):
        _assert_a_timeout_kills_the_group_and_reaps_the_leader(broken, monkeypatch)


def test_output_past_the_cap_stops_the_wait_before_the_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_oversize_output_ends_the_wait_before_any_sleep(vars(runner)["_wait"], monkeypatch)


def test_the_oversize_check_fails_when_the_cap_check_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a copy whose cap check never fires."""
    no_cap = _rebuilt_wait(
        "if os.fstat(captured.fileno()).st_size > MAX_STDOUT_BYTES:", "if False:"
    )

    with pytest.raises(AssertionError, match="the wait ended as 'timeout'"):
        _assert_oversize_output_ends_the_wait_before_any_sleep(no_cap, monkeypatch)
