"""Prompt checks for closing a moved live-check issue only after the record posts."""

from __future__ import annotations

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from tests.factory.factory_helpers import check_contains

PROMPTS = DEFAULT_BLUEPRINT.parent / "prompts"
STAGES = {stage["id"]: stage for stage in load_blueprint(DEFAULT_BLUEPRINT)["stages"]}


def _prompt(name: str) -> str:
    return " ".join((PROMPTS / f"{name}.md").read_text(encoding="utf-8").split())


def _next(stage: str) -> str:
    return " ".join(STAGES[stage]["next"].split())


def test_only_record_closes_a_moved_issue_after_the_append() -> None:
    check_contains(
        _prompt("live-check"),
        "When `moved` is true, change nothing on the issue here: record closes it after",
        "the next cycle measures the entry again",
    )
    check_contains(
        _prompt("record"),
        "After the append succeeds, for each `live_checked` entry with `moved` true",
        "Live-check never closes it",
    )
    check_contains(_next("live-check"), "record closes a moved entry's issue after")


def test_a_drop_is_never_called_the_effect_of_the_fix() -> None:
    check_contains(
        _prompt("record"),
        'Write "failures went down after the merge"',
        "Never write that the fix worked or caused it, here or in the ledger record",
    )
    check_contains(_prompt("live-check"), "It does not say that the fix caused it")
    check_contains(_prompt("live-check"), "When `most_failures` is null", "file no issue")


def test_record_finds_the_issue_and_pre_count_from_the_pending_entry() -> None:
    check_contains(
        _prompt("record"),
        "find the `pending_live_checks` entry with the same `pr`",
        "Its `issue` and `pre_count` name the issue to close",
        "When the entry's `friction_key` is not empty, do the same on each",
        "whose `friction-key` marker equals that key exactly and that",
        "was created before the entry's `merged_at`. An empty key matches no other issue",
        "Leave an issue created after `merged_at` open: it is new evidence",
    )
