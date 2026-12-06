"""Timeout contract of codeql_local_scan.run_wrapper (issue #8031).

The test in test_codeql_local_scan.py once read a clock around a real wrapper process. A loaded
runner can stretch that clock with correct code. This file holds two behaviors as recorded calls.
First, the wait is bounded: it gets LOCAL_TIMEOUT_SECONDS, and a timeout calls `_kill_group` once
with `Popen` called once. That check stubs `_kill_group`, so it does not show what the kill does.
Second, `_kill_group` itself sends SIGKILL to the whole process group and does not kill the leader
alone. The fake wrapper process never spawns and has no pid, so a missed patch fails on the
missing attribute and signals nobody. The fake group leader has a pid, and its check proves
`os.killpg` is replaced by a recorder before it calls anything.
"""

from __future__ import annotations

import os
import signal
from typing import TYPE_CHECKING, NoReturn

import codeql_local_scan as scan
import pytest

from tests.require_support import require
from tests.step_mutants import function_mutant_of

if TYPE_CHECKING:
    import types
    from pathlib import Path

_TIMEOUT = 4
_COMMAND = "wrapper"
_LEADER_PID = 2_147_483_647  # no host has this pid, so a missed patch signals nothing


class _TimedOutWrapper:
    """A wrapper process whose wait always times out."""

    def __init__(self, timeouts: list[float | None]) -> None:
        self._timeouts = timeouts

    def communicate(self, timeout: float | None = None) -> NoReturn:
        self._timeouts.append(timeout)
        raise scan.subprocess.TimeoutExpired(_COMMAND, timeout or 0)


def _assert_a_timeout_kills_the_group_after_the_bounded_wait(
    run_wrapper: types.FunctionType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = run_wrapper.__globals__
    timeouts: list[float | None] = []
    killed: list[_TimedOutWrapper] = []
    launched: list[tuple[list[str], ...]] = []
    process = _TimedOutWrapper(timeouts)

    def fake_popen(
        *command: list[str], **_options: str | bool | int | dict[str, str] | None
    ) -> _TimedOutWrapper:
        launched.append(command)
        return process

    monkeypatch.setitem(scope, "LOCAL_TIMEOUT_SECONDS", _TIMEOUT)
    monkeypatch.setitem(scope, "_kill_group", killed.append)
    monkeypatch.setattr("subprocess.Popen", fake_popen)

    result = run_wrapper(tmp_path, tmp_path / "wrapper.py", ("python",))

    require(len(launched) == 1, f"Popen was called {len(launched)} times, expected once")
    require(result == (None, ""), f"a timeout returned {result}, expected (None, '')")
    require(
        timeouts == [_TIMEOUT],
        f"the wait got timeouts {timeouts}, expected [{_TIMEOUT}] (LOCAL_TIMEOUT_SECONDS)",
    )
    require(killed == [process], f"the group kill ran {len(killed)} times, expected once")


class _GroupLeader:
    """A wrapper process whose group kill is recorded. It records a kill of the leader alone."""

    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    @property
    def pid(self) -> int:
        return _LEADER_PID

    def kill(self) -> None:
        self._calls.append("kill")

    def communicate(self) -> tuple[str, str]:
        self._calls.append("communicate")
        return "", ""


def _assert_the_group_kill_signals_the_whole_group(
    kill_group: types.FunctionType, monkeypatch: pytest.MonkeyPatch
) -> None:
    signals: list[tuple[int, int]] = []
    leader_calls: list[str] = []

    def record_killpg(pid: int, sig: int) -> None:
        signals.append((pid, sig))

    monkeypatch.setattr("os.killpg", record_killpg)
    require(os.killpg is record_killpg, "os.killpg is not the recorder, no group may be signaled")

    kill_group(_GroupLeader(leader_calls))

    require(
        signals == [(_LEADER_PID, signal.SIGKILL)],
        f"the group kill sent {signals}, expected [({_LEADER_PID}, SIGKILL)]",
    )
    require(
        "kill" not in leader_calls,
        f"the group kill also killed the leader alone: {leader_calls}",
    )
    require(
        leader_calls == ["communicate"],
        f"the group kill made the calls {leader_calls} on the leader, expected a reap only",
    )


def test_a_timeout_kills_the_group_after_the_bounded_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _assert_a_timeout_kills_the_group_after_the_bounded_wait(
        scan.run_wrapper, tmp_path, monkeypatch
    )


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            "process.communicate(timeout=LOCAL_TIMEOUT_SECONDS)",
            "process.communicate()",
            "the wait got timeouts",
        ),
        ("        _kill_group(process)\n", "        pass\n", "the group kill ran"),
    ],
    ids=["wait-without-a-limit", "no-group-kill"],
)
def test_the_timeout_check_fails_when_the_code_drops_the_bound_or_the_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: str, new: str, message: str
) -> None:
    """Negative control: the same check on a copy that waits with no limit or never kills."""
    broken = function_mutant_of(scan, "run_wrapper", old, new)

    with pytest.raises(AssertionError, match=message):
        _assert_a_timeout_kills_the_group_after_the_bounded_wait(broken, tmp_path, monkeypatch)


def test_the_group_kill_signals_the_whole_group_with_sigkill(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _assert_the_group_kill_signals_the_whole_group(vars(scan)["_kill_group"], monkeypatch)


def test_the_group_kill_check_fails_when_the_code_kills_only_the_leader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check on a copy that kills the leader and no group."""
    leader_only = function_mutant_of(
        scan, "_kill_group", "os.killpg(process.pid, signal.SIGKILL)", "process.kill()"
    )

    with pytest.raises(AssertionError, match="the group kill sent"):
        _assert_the_group_kill_signals_the_whole_group(leader_only, monkeypatch)
