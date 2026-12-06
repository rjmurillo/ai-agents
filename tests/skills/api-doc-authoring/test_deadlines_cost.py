"""Join bound of the request deadline in api_examples (issue #8031).

Three tests in test_deadlines.py once read a clock around a real socket. A loaded runner can
stretch that clock with correct code. This file holds the same behavior as a recorded argument:
the worker thread is joined with REQUEST_DEADLINE_SECONDS, not with no limit and not with a
longer one. The worker here never runs, so no socket opens and no time passes.
"""

from __future__ import annotations

import types
from collections.abc import Callable
from types import SimpleNamespace

import api_examples as ax
import pytest

from tests.step_mutants import mutant_of

_DEADLINE = 0.4


def _threads_that_never_finish(joins: list[float | None]) -> SimpleNamespace:
    """Build a `threading` stand-in whose worker never runs and records each join timeout."""

    class Worker:
        def __init__(self, target: Callable[[], None], daemon: bool) -> None:
            self.target = target
            self.daemon = daemon
            self.started = False

        def start(self) -> None:
            self.started = True

        def join(self, timeout: float | None = None) -> None:
            joins.append(timeout)

    return SimpleNamespace(Thread=Worker)


def _assert_the_join_is_bounded(
    within_deadline: types.FunctionType, monkeypatch: pytest.MonkeyPatch
) -> None:
    scope = within_deadline.__globals__
    joins: list[float | None] = []
    monkeypatch.setitem(scope, "REQUEST_DEADLINE_SECONDS", _DEADLINE)
    monkeypatch.setitem(scope, "threading", _threads_that_never_finish(joins))
    with pytest.raises(scope["InputError"], match="slower than"):
        within_deadline(lambda: scope["Reply"](200, b""), "http://x/")

    assert joins == [_DEADLINE], (
        f"the worker was joined with {joins}, expected [{_DEADLINE}] (REQUEST_DEADLINE_SECONDS)"
    )


def _rebuilt_within_deadline(old: str, new: str) -> types.FunctionType:
    rebuilt = mutant_of(ax, "_within_deadline", old, new)
    if not isinstance(rebuilt, types.FunctionType):
        pytest.fail("_within_deadline is not a function in the rebuilt source")
    return rebuilt


def test_the_worker_is_joined_with_the_request_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    _assert_the_join_is_bounded(ax._within_deadline, monkeypatch)


@pytest.mark.parametrize(
    "new_join",
    ["worker.join()", "worker.join(REQUEST_DEADLINE_SECONDS * 100)"],
    ids=["no-limit", "limit-one-hundred-times-longer"],
)
def test_the_join_check_fails_when_the_join_bound_is_wrong(
    monkeypatch: pytest.MonkeyPatch, new_join: str
) -> None:
    """Negative control: the same check on a copy that joins with another limit."""
    unbounded = _rebuilt_within_deadline("worker.join(REQUEST_DEADLINE_SECONDS)", new_join)

    with pytest.raises(AssertionError, match="the worker was joined with"):
        _assert_the_join_is_bounded(unbounded, monkeypatch)
