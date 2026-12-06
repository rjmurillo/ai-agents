"""Timeout contract of codeql_local_scan.run_wrapper (issue #8031).

The test in test_codeql_local_scan.py once read a clock around a real wrapper process. A loaded
runner can stretch that clock with correct code. This file holds the same behavior as recorded
calls: the wait gets LOCAL_TIMEOUT_SECONDS, and a timeout kills the group. The fake process never
spawns, and it has no pid, so a missed patch fails on the missing attribute and signals nobody.
"""

from __future__ import annotations

import types
from typing import TYPE_CHECKING

import codeql_local_scan as scan
import pytest

from tests.require_support import require
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from pathlib import Path

_TIMEOUT = 4
_COMMAND = "wrapper"


class _TimedOutWrapper:
    """A wrapper process whose wait always times out."""

    def __init__(self, timeouts: list[float | None]) -> None:
        self._timeouts = timeouts

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        self._timeouts.append(timeout)
        raise scan.subprocess.TimeoutExpired(_COMMAND, timeout or 0)


def _assert_a_timeout_kills_the_group_after_the_bounded_wait(
    run_wrapper: types.FunctionType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = run_wrapper.__globals__
    timeouts: list[float | None] = []
    killed: list[_TimedOutWrapper] = []
    process = _TimedOutWrapper(timeouts)
    monkeypatch.setitem(scope, "LOCAL_TIMEOUT_SECONDS", _TIMEOUT)
    monkeypatch.setitem(scope, "_kill_group", killed.append)
    monkeypatch.setattr("subprocess.Popen", lambda *_args, **_kwargs: process)

    result = run_wrapper(tmp_path, tmp_path / "wrapper.py", ("python",))

    require(result == (None, ""), f"a timeout returned {result}, expected (None, '')")
    require(
        timeouts == [_TIMEOUT],
        f"the wait got timeouts {timeouts}, expected [{_TIMEOUT}] (LOCAL_TIMEOUT_SECONDS)",
    )
    require(killed == [process], f"the group kill ran {len(killed)} times, expected once")


def _rebuilt_run_wrapper(old: str, new: str) -> types.FunctionType:
    rebuilt = mutant_of(scan, "run_wrapper", old, new)
    if not isinstance(rebuilt, types.FunctionType):
        pytest.fail("run_wrapper is not a function in the rebuilt source")
    return rebuilt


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
    broken = _rebuilt_run_wrapper(old, new)

    with pytest.raises(AssertionError, match=message):
        _assert_a_timeout_kills_the_group_after_the_bounded_wait(broken, tmp_path, monkeypatch)
