"""A cycle that linked a prerequisite is blocked, not a worked no-pr."""

from __future__ import annotations

from typing import cast

import pytest

from scripts.factory import loop_ledger, loop_shipped, loop_streak
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT, CycleRecord, Json
from tests.factory.factory_helpers import check_equal, check_flag, record_with

TYPES = load_blueprint(DEFAULT_BLUEPRINT)["types"]


def _rec(cycle: int, outcome: str, **fields: Json) -> CycleRecord:
    base = dict(record_with(cycle, outcome, []))
    base.update(fields)
    return cast("CycleRecord", base)


def test_a_no_pr_cycle_with_no_worked_issue_and_a_blocker_is_blocked_only() -> None:
    only = _rec(2, "no-pr", worked=[], blocked=[8181])
    check_flag(loop_shipped.is_blocked_only(only, [8181]), "blocked only", expected=True)


@pytest.mark.parametrize(
    "other",
    [
        _rec(2, "no-pr", worked=[5], blocked=[8181]),
        _rec(2, "no-pr", worked=[], blocked=[]),
        _rec(2, "no-pr", worked=[]),
        _rec(2, "error", worked=[], blocked=[8181]),
        _rec(2, "pr", worked=[], blocked=[8181]),
    ],
)
def test_other_cycles_are_not_blocked_only(other: CycleRecord) -> None:
    check_flag(loop_shipped.is_blocked_only(other, [8181]), "blocked only", expected=False)


def test_a_blocked_only_cycle_does_not_count_toward_the_abort_streak() -> None:
    records = [_rec(1, "no-pr"), _rec(2, "no-pr", worked=[], blocked=[8181]), _rec(3, "no-pr")]
    state = loop_streak.summarize_ledger(records, 3, open_blocked=[8181])
    check_equal(
        [state["streak_without_pr"], state["abort"], state["last_cycle"]], [2, False, 3], "state"
    )


def test_a_worked_no_pr_cycle_with_a_blocker_still_counts() -> None:
    records = [_rec(1, "no-pr"), _rec(2, "no-pr", worked=[5], blocked=[8181])]
    check_equal(loop_streak.summarize_ledger(records, 3)["streak_without_pr"], 2, "streak")


def test_the_record_type_accepts_a_blocked_list() -> None:
    one = cast("Json", _rec(2, "no-pr", worked=[], blocked=[8181]))
    check_equal(loop_ledger.validate_cycle_record(one, TYPES), [], "errors")


@pytest.mark.parametrize("value", ["8181", [True], ["8181"], 8181])
def test_the_record_type_rejects_a_bad_blocked_value(value: Json) -> None:
    one = cast("Json", _rec(2, "no-pr", worked=[], blocked=value))
    check_flag(bool(loop_ledger.validate_cycle_record(one, TYPES)), "errors", expected=True)
