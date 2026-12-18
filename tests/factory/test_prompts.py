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
def test_exit_texts_route_to_record_without_an_impossible_pr_outcome(stage: str) -> None:
    text = _next(stage)
    check_contains(text, "go to record with outcome no-pr when no ready finding is left")
    check_flag("already merged" in text, "the impossible pr caveat", expected=False)


@pytest.mark.parametrize("name", EXIT_STAGES)
def test_exit_prompts_route_to_no_pr_without_the_pr_caveat(name: str) -> None:
    text = _prompt(name)
    check_contains(text, "outcome `no-pr`")
    check_flag("already merged" in text, "the impossible pr caveat", expected=False)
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


def test_ship_has_a_gate_exit_and_a_check_paths_exit_and_never_records_an_unmerged_pr() -> None:
    text = _prompt("ship")
    check_contains(text, "Gate exit: when a re-run eval fails the gate, close the PR")
    check_contains(text, "Check-paths exit: when `check-paths` exits non-zero in step 2, 4, or 5")
    check_contains(text, "Read the `reason` field of its JSON and the `offending` list")
    check_contains(
        text, "Exit 1 with a non-empty `offending` list, or `reason` `merge_conflict`: close the PR"
    )
    check_contains(
        text, "Exit 1 with `reason` `stale_ref`: leave the PR open, run `git fetch origin`"
    )
    check_contains(
        text, "run `check-paths` again, up to 2 times. Do not mark the finding attempted"
    )
    check_contains(
        text, "Exit 2 or 3: leave the PR open and run `check-paths` again, up to 2 times"
    )
    check_contains(text, "Any other exit 1 (no offenders and no `reason`")
    check_contains(
        text,
        "close the PR with a comment that names the exit, mark nothing, and go to record"
        " with outcome `error`",
    )
    check_contains(text, "counts toward the abort streak like `no-pr`")
    check_contains(text, "do not merge")
    check_contains(text, "Never record outcome `pr` without a verified merge")
    check_contains(text, "go to record with outcome `no-pr` when no ready finding is left")
    stage = _next("ship")
    check_contains(stage, "Go to record with outcome pr only after a verified merge")
    check_contains(
        stage, "exits 1 with a non-empty offending list or the reason merge_conflict, do not merge"
    )
    check_contains(
        stage, "exits 1 with the reason stale_ref, leave the PR open, run git fetch origin"
    )
    check_contains(stage, "If it exits 2 or 3, run it again, up to 2 times")
    check_contains(
        stage,
        "exits 1 with no offenders and no reason, or a retry limit is reached, close the PR",
    )
    check_contains(stage, "An error record counts toward the abort streak like no-pr")
    check_contains(stage, "go to record with outcome no-pr when no ready finding is left")


def test_live_check_looks_issues_up_by_key_and_uses_the_post_merge_issue_as_evidence() -> None:
    text = _prompt("live-check")
    check_contains(text, "yourself, open and closed")
    check_contains(text, "Do not rely on the `queue` `shipped` list")
    check_contains(text, "its number matches a shipped entry, or its key matches a pending entry")
    check_contains(text, "created before `merged_at`")
    check_contains(text, "An open issue for the same key created after `merged_at` is `ready`")
    check_contains(text, "An open issue carries the key and was created after `merged_at`")
    check_contains(
        text, "Skip a ready finding whose `friction_key` this cycle's `live_checked` list contains"
    )
    check_contains(
        _next("live-check"), "skipping a finding whose friction key a live check measured"
    )


def test_intake_states_the_real_shipped_rule() -> None:
    text = _prompt("intake")
    check_contains(text, "its number matches the entry's `issue`")
    check_contains(text, "its `friction_key` matches a pending entry and it was created before")
    check_contains(text, "An open issue for the same key created after `merged_at` is `ready`")


@pytest.mark.parametrize(
    "pattern",
    [
        "src/claude/skills/skillopt/scripts/_skillopt_trust.py",
        "scripts/github_core/**",
        "scripts/__init__.py",
        "pyproject.toml",
        "uv.lock",
    ],
)
def test_the_trust_and_build_files_are_protected(pattern: str) -> None:
    patterns = BLUEPRINT["config"]["protected_paths"]
    check_in(pattern, patterns, "protected paths")
    sample = pattern.replace("**", "api.py")
    check_equal(match_protected(sample, patterns), pattern, "match")


def test_the_cycle_comment_in_the_blueprint_agrees_with_record_md() -> None:
    text = " ".join(DEFAULT_BLUEPRINT.read_text(encoding="utf-8").split())
    check_contains(text, "A cycle with no work writes nothing")
    check_contains(text, "a no-pr record that does not count")
    check_flag(
        "writes no ledger record and does not count" in text, "stale comment", expected=False
    )
    check_contains(_prompt("record"), "It is a no-op: it appends no ledger record")


def test_ship_has_a_merge_exit_that_records_an_error_without_an_attempt_marker() -> None:
    text = _prompt("ship")
    check_contains(
        text,
        "Merge exit: when `merge_pr.py` exits non-zero, the merge commit is not on `origin/main`",
        "still red after 3 rounds of fixes, close the PR with a comment that names the cause",
        "mark nothing, and go to record with outcome `error`",
    )
    check_contains(
        _next("ship"),
        "If merge_pr.py exits non-zero, the merge commit is not on origin/main",
        "red after 3 fix rounds, close the PR with a comment that names the cause",
        "go to record with outcome error and no attempt marker",
    )


def test_candidate_copies_the_check_paths_exits_of_ship_with_the_same_limits() -> None:
    text = _prompt("candidate")
    check_contains(
        text,
        "Read the `reason` field of the JSON and the `offending` list, not the message",
        "Exit 1 with a non-empty `offending` list: drop the protected or non-eval edit",
        "mark the finding attempted",
        "Exit 1 with `reason` `merge_conflict`: rebuild the branch",
        "once, and run `check-paths` again. A second `merge_conflict`: mark the finding attempted",
        "Exit 1 with `reason` `stale_ref`: run `git fetch origin`",
        "and run `check-paths` again, up to 2 times",
        "Exit 2 or 3: run `check-paths` again, up to 2 times",
        "Any other exit 1 (no offenders and no `reason`",
        "go to record with outcome `error`",
    )
    check_contains(
        _next("candidate"),
        "drop the protected edit from the branch and run it again",
        "reason merge_conflict, rebuild the branch once, then mark the finding attempted",
        "reason stale_ref, run git fetch origin and run it again, up to 2 times",
        "If it exits 2 or 3, run it again, up to 2 times",
        "go to record with outcome error and no attempt marker",
    )


def test_record_retries_a_failed_append_and_points_at_every_error_exit() -> None:
    text = _prompt("record")
    check_contains(
        text,
        "When it exits 3, run it again, up to 2 times. When it still fails, end the cycle",
        "counts it as one `error` cycle in the abort streak",
        "Outcome `error` covers every error exit in `prompts/candidate.md`",
        "`prompts/ship.md` (check-paths exit and merge exit)",
    )


def test_hypothesize_stage_sends_a_fix_that_needs_a_protected_path_to_attempted() -> None:
    check_contains(
        _next("hypothesize"),
        "or the fix needs a path from protected_paths, comment on the issue with the reason",
    )
    check_contains(
        _prompt("hypothesize"), "or the fix needs a protected path from `protected_paths`"
    )
