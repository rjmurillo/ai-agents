"""The loop prompts and blueprint stages say what the commands enforce."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory.loop_config import load_blueprint, schema_for, type_errors, type_expr_ok
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.factory.loop_paths import match_protected
from scripts.factory.loop_queue import STATUSES
from tests.factory.factory_helpers import (
    check_contains,
    check_equal,
    check_flag,
    check_in,
    record_with,
)

if TYPE_CHECKING:
    from scripts.factory.loop_config import Stage
    from scripts.factory.loop_core import JsonObject

PROMPTS = DEFAULT_BLUEPRINT.parent / "prompts"
BLUEPRINT = load_blueprint(DEFAULT_BLUEPRINT)
STAGES = {stage["id"]: stage for stage in BLUEPRINT["stages"]}
TYPES = BLUEPRINT["types"]
EXIT_STAGES = ["hypothesize", "baseline", "gate"]
CAVEAT = "outcome pr when this cycle already merged one"


def _prompt(name: str) -> str:
    return " ".join((PROMPTS / f"{name}.md").read_text(encoding="utf-8").split())


def _next(stage: str) -> str:
    return " ".join(STAGES[stage]["next"].split())


def test_stage_order_ends_at_ship_then_record() -> None:
    ids = [stage["id"] for stage in BLUEPRINT["stages"]]
    check_equal(
        ids,
        ["intake", "live-check", "hypothesize", "baseline", "candidate", "gate", "ship", "record"],
        "stage order",
    )


@pytest.mark.parametrize("stage", EXIT_STAGES)
def test_exit_texts_route_to_record_with_the_pr_caveat(stage: str) -> None:
    text = _next(stage)
    check_contains(text, "go to record with outcome no-pr when no ready finding is left")
    check_contains(text, CAVEAT)


@pytest.mark.parametrize("name", EXIT_STAGES)
def test_exit_prompts_carry_the_same_caveat(name: str) -> None:
    text = _prompt(name)
    check_contains(text, "outcome `no-pr`")
    check_contains(text, "outcome `pr` when this cycle already merged one")
    check_contains(text, "`config.attempt_marker`")


def test_ship_ends_the_cycle_and_goes_to_record() -> None:
    stage: Stage = STAGES["ship"]
    check_contains(_next("ship"), "Go to record with outcome pr")
    check_in("shipped", stage["outputs"], "ship outputs")
    check_in("finding", stage["inputs"], "ship inputs")


def test_ship_prompt_refs_the_issue_and_never_closes_it() -> None:
    text = _prompt("ship")
    check_contains(text, "`Refs #<issue>`")
    check_flag("Closes #" in text, "closing keyword with an issue number", expected=False)
    check_contains(text, "Do not wait for a rescan")


def test_live_check_takes_the_pending_entries_and_returns_live_checked() -> None:
    stage = STAGES["live-check"]
    check_equal(stage["inputs"], {"pending_live_checks": "list[Shipped]"}, "inputs")
    check_equal(stage["outputs"], {"live_checked": "list[LiveChecked]"}, "outputs")


def test_live_check_prompt_states_the_moved_rule() -> None:
    text = _prompt("live-check")
    for phrase in (
        "never waits for a rescan",
        "lower than `pre_count`",
        "The judge closed the issue for the key after `merged_at`",
        "A judge scan that ran after `merged_at` opened no issue for the key",
        "A manual close, a close before `merged_at`",
        "leave it pending",
        "friction issue that names the merged PR and both counts",
        "NOT MEASURED or PARTIAL",
    ):
        check_contains(text, phrase)


def test_live_check_runs_the_scoreboard_once_outside_the_entry_list() -> None:
    text = _prompt("live-check")
    check_contains(text, "once in every cycle that records")
    check_contains(text, "whether or not `pending_live_checks` is empty")
    check_flag(
        text.index("## Scoreboard") > text.index("## Measure"),
        "scoreboard comes after the per-entry steps",
        expected=True,
    )
    entries = text[text.index("## Measure") : text.index("## Scoreboard")]
    check_flag("scoreboard" in entries.lower(), "scoreboard inside the entry list", expected=False)


def test_ship_gates_every_behavior_changing_fix_and_merges_main_before_check_paths() -> None:
    text = _prompt("ship")
    check_contains(text, "rerun the same eval and apply the gate decision rule")
    check_contains(text, "Merge only when the revised candidate still passes the gate")
    check_contains(text, "close the PR")
    check_contains(text, "its numbers are the ones for the head you will merge")
    check_contains(text, '"merged_at"')
    first_check = text.index("check-paths")
    check_flag(
        text.index("merge the latest `origin/main`") < first_check,
        "main is merged before the first check-paths",
        expected=True,
    )
    check_contains(text, "Merge the latest `origin/main` first, then rerun `check-paths`")


def test_protected_paths_include_the_governance_files() -> None:
    patterns = BLUEPRINT["config"]["protected_paths"]
    check_in(".agents/governance/**", patterns, "protected paths")
    check_equal(
        match_protected(".agents/governance/rules.md", patterns), ".agents/governance/**", "match"
    )


def test_intake_claims_only_when_there_is_work() -> None:
    text = _prompt("intake")
    check_contains(text, "If the ledger `abort` is true, go to record with outcome `aborted`")
    check_contains(text, "do not claim, append no ledger record, and do not go to live-check")
    check_contains(text, "A cycle with no work leaves no claim behind")
    check_flag(
        text.index('"Find the evidence"') < text.index("improvement_loop.py claim"),
        "the rescan check comes before the claim",
        expected=True,
    )
    check_contains(_next("intake"), "do not claim and append no record")


def test_record_releases_nothing_because_a_claimed_cycle_always_records() -> None:
    text = _prompt("record")
    check_contains(text, "A claim is superseded by the next ledger record")
    check_contains(text, "Run the scoreboard here when live-check did not run this cycle")


def test_intake_and_record_feed_the_ledger_fields() -> None:
    check_in("pending_live_checks", STAGES["intake"]["outputs"], "intake outputs")
    check_in("shipped", STAGES["record"]["inputs"], "record inputs")
    check_in("live_checked", STAGES["record"]["inputs"], "record inputs")
    check_contains(_prompt("intake"), "`pending_live_checks`")
    check_contains(_prompt("record"), "`live_checked`")
    check_contains(_prompt("record"), "The abort streak skips such a record")


def test_intake_lists_every_queue_status() -> None:
    text = _prompt("intake")
    for status in STATUSES:
        check_contains(text, f"`{status}`")


def test_any_non_zero_claim_exit_ends_the_cycle() -> None:
    check_contains(_prompt("intake"), "Any non-zero exit ends this cycle with nothing recorded")
    check_contains(_next("intake"), "Any non-zero exit from the claim ends the cycle")


def test_optional_marker_is_part_of_the_type_syntax() -> None:
    names = {"Shipped"}
    check_flag(type_expr_ok("list[Shipped]?", names), "optional list", expected=True)
    check_flag(type_expr_ok("list[Unknown]?", names), "optional unknown", expected=False)


def test_an_optional_field_may_be_absent_but_is_checked_when_present() -> None:
    types = {"Box": {"size": "int", "tags": "list[str]?"}}
    check_equal(schema_for("Box", types)["required"], ["size"], "required")
    check_equal(type_errors({"size": 1}, "Box", types), [], "without tags")
    check_equal(type_errors({"size": 1, "tags": ["a"]}, "Box", types), [], "with tags")
    check_flag(bool(type_errors({"size": 1, "tags": [1]}, "Box", types)), "bad tags", expected=True)


def test_cycle_record_type_accepts_a_record_with_and_without_the_new_lists() -> None:
    plain = cast("JsonObject", dict(record_with(1, "no-pr", [])))
    check_equal(type_errors(plain, "CycleRecord", TYPES), [], "plain record")
    shipped: JsonObject = {
        "issue": 1,
        "friction_key": "k",
        "pr": "p",
        "pre_count": 2,
        "merged_at": "2026-02-01T00:00:00Z",
    }
    checked: JsonObject = {"friction_key": "k", "pr": "p", "post_count": 0, "moved": True}
    full: JsonObject = {**plain, "shipped": [shipped], "live_checked": [checked]}
    check_equal(type_errors(full, "CycleRecord", TYPES), [], "full record")
    extra: JsonObject = {**plain, "shipped": [{**shipped, "note": "x"}]}
    check_flag(bool(type_errors(extra, "CycleRecord", TYPES)), "extra field", expected=True)
