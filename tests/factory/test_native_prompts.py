"""The prompts and the blueprint keep per-issue state in labels and dependencies."""

from __future__ import annotations

import re

import pytest

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from tests.factory.factory_helpers import check_contains, check_equal, check_flag

PROMPTS = DEFAULT_BLUEPRINT.parent / "prompts"
STAGES = {stage["id"]: stage for stage in load_blueprint(DEFAULT_BLUEPRINT)["stages"]}
BLUEPRINT_TEXT = " ".join(
    re.sub(r"(?m)^\s*#\s?", "", DEFAULT_BLUEPRINT.read_text(encoding="utf-8")).split()
)
MARK_CMD = "improvement_loop.py mark-attempted --issue <number>"
RELATION = (
    "set_issue_relationship.py --issue <finding> --relation blocked-by --target <prerequisite>"
)
PROMPT_NAMES = [path.stem for path in sorted(PROMPTS.glob("*.md"))]


def _prompt(name: str) -> str:
    return " ".join((PROMPTS / f"{name}.md").read_text(encoding="utf-8").split())


def _next(stage: str) -> str:
    return " ".join(STAGES[stage]["next"].split())


@pytest.mark.parametrize("name", ["hypothesize", "candidate", "gate", "ship"])
def test_a_failed_attempt_runs_mark_attempted_and_comments_as_history(name: str) -> None:
    check_contains(
        _prompt(name),
        "Mark attempted: post one comment with the numbers or paths (history only), then run",
        MARK_CMD,
        "The `friction:attempted` label is the state. No comment text decides it.",
    )


@pytest.mark.parametrize("name", ["hypothesize", "baseline", "candidate", "ship"])
def test_a_missing_prerequisite_is_filed_and_linked_never_marked_attempted(name: str) -> None:
    check_contains(
        _prompt(name),
        "Missing prerequisite:",
        "file the prerequisite as its own friction issue in judge schema v1",
        RELATION,
        "Never mark the finding attempted",
        "list it in the record's `blocked` list, and do not list it in `worked`",
        "A cycle that only blocked findings is not a worked `no-pr`",
    )


def test_the_baseline_treats_an_eval_that_cannot_be_built_as_a_prerequisite() -> None:
    text = _prompt("baseline")
    check_contains(text, "the eval is a missing prerequisite")
    check_flag("Mark attempted:" in text, "mark-attempted paragraph", expected=False)
    check_contains(_next("baseline"), "link it to this finding with a blocked-by dependency")
    check_contains(_next("baseline"), "do not mark the finding attempted")


def test_the_record_lists_blocked_findings() -> None:
    check_contains(
        _prompt("record"),
        "Add `blocked` when this cycle linked a finding to a prerequisite",
        "List such a finding in `blocked`, never in `worked`",
        "A cycle that only blocked findings appends a `no-pr` record with an empty `worked`",
    )


def test_the_intake_next_runs_intake_sync_first() -> None:
    check_contains(_next("intake"), "Run intake-sync")


def test_the_intake_prompt_names_the_gate_paths_and_the_statuses() -> None:
    check_contains(
        _prompt("intake"),
        "by count (`min_failed_runs` failed runs) or by rate (at least `min_rate_runs` runs and",
        "`failed_runs / total_runs` of `min_failure_rate` or more)",
        "`total_runs`, `failure_rate`, and `gate_path`",
        "`untrusted`, `shipped`, `attempted`, `blocked`, `unmeasured`, `needs_format`",
        "The queue reads no issue comments",
        "The item lists `missing_fields`",
    )


def test_the_blueprint_states_the_native_state_rule_and_the_label_map() -> None:
    check_contains(
        BLUEPRINT_TEXT,
        "Blockers and state live in GitHub native facilities, in this order: an issue "
        "dependency (blocked by, blocking) for a prerequisite, a sub-issue for decomposition, "
        "a label for state.",
        "Never an HTML marker comment, and never a state word in a comment body.",
        "friction:attempted the loop worked the issue and no fix cleared the eval gate.",
        "friction:unmeasured set by the friction judge",
        "friction:needs-format set and cleared by `intake-sync`",
        "friction:below-threshold set and cleared by `intake-sync`",
        "blocked: an open issue in the blocked_by dependencies",
        "The ledger issue (cycle and claim records) and the PR-body ship marker stay.",
    )


def test_the_blueprint_gate_text_names_both_paths() -> None:
    check_contains(
        BLUEPRINT_TEXT,
        "a finding also qualifies when it has at least min_rate_runs runs and its failed share",
        "is at least min_failure_rate (failed_runs / total_runs)",
    )


@pytest.mark.parametrize("name", PROMPT_NAMES)
def test_no_prompt_uses_the_retired_attempt_marker(name: str) -> None:
    text = _prompt(name)
    check_flag("attempt_marker" in text, "attempt_marker", expected=False)
    check_flag("factory-loop:attempt" in text, "attempt marker text", expected=False)


def test_no_stage_text_uses_the_retired_attempt_marker() -> None:
    joined = " ".join(_next(stage) for stage in STAGES)
    check_flag("attempt marker" in joined, "attempt marker", expected=False)
    check_equal("unparsed" in joined, False, "unparsed")
