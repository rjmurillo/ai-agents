"""Third review: newline paths, hand-edited records, the error outcome, usage errors."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import loop_ledger, loop_paths, loop_queue, loop_shipped
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from tests.factory.factory_helpers import (
    CONFIG,
    PR_URL,
    check_equal,
    check_flag,
    issue,
    pr_record,
    record,
    record_with,
)

if TYPE_CHECKING:
    from scripts.factory.loop_core import CycleRecord, Json, JsonObject

PATTERNS = load_blueprint(DEFAULT_BLUEPRINT)["config"]["protected_paths"]


@pytest.mark.parametrize(
    ("path", "pattern"),
    [
        ("evals/x\ny/case.yaml", "evals/**"),
        (".github/workflows/a\nb/ci.yml", ".github/workflows/**"),
        ("scripts/factory/a\r\nb.py", "scripts/factory/**"),
    ],
)
def test_a_newline_in_a_path_does_not_escape_a_tree_pattern(path: str, pattern: str) -> None:
    check_equal(loop_paths.match_protected(path, PATTERNS), pattern, "pattern")


@pytest.mark.parametrize(
    "path",
    ["evals/x\ny/case.yaml", ".github/workflows/a\nb/ci.yml", "docs/a\x01b.md", "docs/a\x7fb.md"],
)
def test_a_control_character_path_is_an_offender(path: str) -> None:
    offenders = loop_paths.find_offenders([path], PATTERNS, "branch")
    check_equal([item["path"] for item in offenders], [path], "offenders")


def test_a_control_character_path_in_an_unprotected_directory_names_the_reason() -> None:
    offenders = loop_paths.find_offenders(["docs/a\tb.md"], PATTERNS, "branch")
    check_equal([item["pattern"] for item in offenders], [loop_paths.CONTROL_CHARACTERS], "pattern")


def test_a_plain_path_in_an_unprotected_directory_is_no_offender() -> None:
    check_equal(loop_paths.find_offenders(["docs/a b.md"], PATTERNS, "branch"), [], "offenders")


def _hand_edited(shipped: Json, live_checked: Json) -> CycleRecord:
    rec = pr_record(1)
    rec_json = cast("JsonObject", rec)
    rec_json["shipped"] = shipped
    rec_json["live_checked"] = live_checked
    return rec


@pytest.mark.parametrize("value", [5, True, "text", {"a": 1}, None, 1.5])
def test_a_record_whose_lists_hold_other_values_does_not_crash(value: Json) -> None:
    bad = _hand_edited(value, value)
    state = loop_shipped.shipped_state([bad])
    queue = loop_queue.build_queue([issue(7, None)], {}, CONFIG, state)
    summary = loop_ledger.summarize_ledger([bad], 3)
    check_equal(
        [state.entries, state.pending, queue["shipped"], summary["last_cycle"]],
        [[], [], [], 1],
        "state",
    )


def test_non_dict_items_in_the_lists_are_skipped() -> None:
    bad = _hand_edited([5, "x", None], [1, [2]])
    check_equal(loop_shipped.shipped_entries(bad), [], "shipped")
    check_equal(loop_shipped.live_checked_entries(bad), [], "live_checked")


def test_a_valid_entry_beside_junk_is_kept() -> None:
    good = pr_record(1)
    entries = cast("list[Json]", [5, *cast("list[Json]", good["shipped"])])
    bad = _hand_edited(entries, [])
    check_equal(len(loop_shipped.shipped_entries(bad)), 1, "entries")


def _error(cycle: int) -> CycleRecord:
    return record_with(cycle, "error", [])


def test_an_error_record_does_not_advance_the_abort_streak() -> None:
    state = loop_ledger.summarize_ledger([record(1, "no-pr"), _error(2), _error(3)], 2)
    check_equal(
        [state["streak_without_pr"], state["abort"], state["last_cycle"]], [1, False, 3], "state"
    )


def test_an_error_record_does_not_end_the_streak() -> None:
    state = loop_ledger.summarize_ledger([record(1, "no-pr"), _error(2), record(3, "no-pr")], 2)
    check_equal([state["streak_without_pr"], state["abort"]], [2, True], "state")


def test_an_error_record_is_valid_without_prs_and_invalid_with_one() -> None:
    types = load_blueprint(DEFAULT_BLUEPRINT)["types"]
    check_equal(
        loop_ledger.validate_cycle_record(cast("JsonObject", _error(1)), types), [], "errors"
    )
    with_pr = record_with(1, "error", [PR_URL])
    check_flag(
        bool(loop_ledger.validate_cycle_record(cast("JsonObject", with_pr), types)),
        "rejected",
        expected=True,
    )
