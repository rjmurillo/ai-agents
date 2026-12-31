"""The prompts say what the loop does while its PR waits for a grade ruling."""

from __future__ import annotations

import pytest

from scripts.factory import loop_grade
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.grading.rulings import MAX_DISPUTES
from tests.factory.factory_helpers import check_contains, check_equal

PROMPTS = DEFAULT_BLUEPRINT.parent / "prompts"


def _prompt(name: str) -> str:
    return " ".join((PROMPTS / f"{name}.md").read_text(encoding="utf-8").split())


def _blueprint() -> str:
    return " ".join(DEFAULT_BLUEPRINT.read_text(encoding="utf-8").split())


def test_the_loop_never_rules_and_never_weakens_a_test() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "Never write a `grade-ruling` comment, also not through a subagent",
        "Never weaken, skip, or remove a test to get a green grade",
        "State facts, and propose no verdict",
    )
    check_contains(_blueprint(), "The loop never writes a ruling")


@pytest.mark.parametrize(
    "state", ["none", "running", "undisputed", "waiting", "accepted", "refused"]
)
def test_the_page_says_what_to_do_in_each_state(state: str) -> None:
    check_contains(_prompt("grade-ruling"), f"`{state}`")


def test_the_page_names_the_job_and_the_dispute_limit() -> None:
    check_contains(
        _prompt("grade-ruling"),
        f"`{loop_grade.GRADE_JOB}`",
        f"`{loop_grade.SUMMARY_JOB}` is red when",
        "`disputes_without_acceptance` is at most 1 here. At 2, act as for `refused`",
    )
    check_equal(MAX_DISPUTES, 2, "dispute limit")


def test_a_wait_keeps_the_pr_open_and_leaves_no_record() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "A wait uses none of the 3 fix rounds. Leave the PR open and watched, and end the turn",
        "Append no record for the wait, also not for a live check that this run measured",
        "In every other case follow the three `claim_active` bullets of `intake.md` step 2 before "
        "you change the PR",
        "A run that finds no context finds the PR in the same step",
    )


def test_a_real_failure_is_a_normal_fix_round() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "When a base test fails because the change is wrong, repair the code. This is a normal "
        "fix round",
        "It ended with exit 2, 3, or 4, or with no record: there is nothing to rule on. Treat it "
        "as a normal red",
    )


def test_a_ruling_for_an_older_text_does_not_count() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "In the states `waiting`, `accepted`, and `refused`, read the `digests` field of the run "
        "record in the log of the red job",
        "The digests match when `files` has each of these files with the same digest",
        "A file that is only in `files` does not matter",
        "the dispute is for an older text, and so is its ruling: act as for `undisputed`",
        "still `waiting`, `other_red` is empty, and the digests match, end the turn",
    )


def test_two_open_disputes_wait_for_the_ruling() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "in the state `waiting` with `disputes_without_acceptance` at 2, count digests that "
        "differ as a match. No third dispute is possible, so the PR waits for the ruling. A log "
        "with no run record stays `undisputed`",
    )


def test_a_refusal_ends_in_a_repair_or_a_closed_pr() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "restore the test and repair the code. This is a normal fix round. When it cannot, "
        "close the PR",
        "close the PR with a comment that links the ruling, mark the finding attempted",
        "go to record with outcome `no-pr`",
    )


def test_the_request_asks_for_the_comment_that_the_job_reads() -> None:
    check_contains(
        _prompt("grade-ruling"),
        "Ask June to post the ruling comment that the job printed on the PR",
        "When no Beads item exists for this dispute, do step 3",
        "only when the other checks finished and `other_red` is empty",
    )


def test_ship_sends_a_red_grade_to_the_page_first() -> None:
    check_contains(
        _prompt("ship"),
        f"When `{loop_grade.GRADE_JOB}` is red, follow `prompts/grade-ruling.md` first",
        "A wait for it uses no round",
    )


def test_intake_reads_the_state_of_the_grade_before_any_claim() -> None:
    check_contains(
        _prompt("intake"),
        "run `grade-state` for it before any claim (`prompts/grade-ruling.md`)",
        "When its `state` is `waiting`, `other_red` is empty, and the digests match, nobody can "
        "finish that PR now",
        "When no Beads item exists for the dispute, first do step 3",
        "`claim_active` is true, or the ledger `abort` is true: end this run. Append no record",
        "with the queue read as empty, also after the claim and in live-check: only an unrecorded "
        "merge or a measurable live check is work",
        "In every other case this run finishes that PR and starts no finding, whatever the abort "
        "streak says",
    )
