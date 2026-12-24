"""Fence rules for the Measured cost section, and prose total-run precedence."""

from __future__ import annotations

import pytest

from scripts.factory import loop_judge, loop_queue
from src.claude.skills.friction.scripts import friction_schema
from tests.factory.factory_helpers import CONFIG, check_equal, check_flag, issue

COST_HEAD = "## Measured cost\n\n- 8 failed_tool_calls (w)\n\n"
EVIDENCE = "\n## Evidence\n\n- failed_runs: 20 (w)\n"


def _status(body: str) -> str:
    queue = loop_queue.build_queue([issue(1, body)], CONFIG)
    found = [status for status in loop_queue.STATUSES if queue[status]]
    check_equal(len(found), 1, "one status")
    return found[0]


def _unmeasured(body: str) -> bool:
    return friction_schema.is_unmeasured(friction_schema.sections(body)["Measured cost"])


@pytest.mark.parametrize(
    "fenced",
    [
        "~~~\n- cost: unmeasured\n~~~\n",
        "````\n```\n- cost: unmeasured\n```\n````\n",
        "```\n- cost: unmeasured\n",
    ],
    ids=["tilde", "longer-outer-fence", "unclosed"],
)
def test_a_fenced_unmeasured_line_in_the_cost_section_stays_measured(fenced: str) -> None:
    body = COST_HEAD + fenced + EVIDENCE
    check_flag(_unmeasured(body), "unmeasured", expected=False)


def test_a_real_unmeasured_line_after_a_tilde_fence_still_counts() -> None:
    body = "## Measured cost\n\n~~~\nexample\n~~~\n- cost: unmeasured\n"
    check_flag(_unmeasured(body), "unmeasured", expected=True)


def test_the_unmeasured_line_with_crlf_endings_still_counts() -> None:
    body = "## Measured cost\r\n\r\n- cost: unmeasured\r\n- Reason: none\r\n"
    check_flag(_unmeasured(body), "unmeasured", expected=True)


def test_a_fenced_cost_line_is_not_counted_as_cost() -> None:
    body = "## Measured cost\n\n~~~\n- 8 failed_tool_calls (w)\n~~~\n" + EVIDENCE
    parsed = loop_judge.parse_judge_body(body, CONFIG["judge_format"])
    check_equal(parsed.data["cost"], {}, "cost")


def test_total_runs_wins_over_completed_runs_in_prose() -> None:
    body = "Completed runs: 5\nTotal runs: 50\nFailed runs: 3\nRetries: 1"
    check_equal(_status(body), "below_threshold", "status")


@pytest.mark.parametrize("word", ["Subtotal runs", "Uncompleted runs"])
def test_a_total_inside_another_word_is_not_read(word: str) -> None:
    body = f"Failed runs: 4\n{word}: 5\nRetries: 1"
    check_equal(_status(body), "below_threshold", "status")


def test_a_fence_line_indented_four_spaces_does_not_close_the_block() -> None:
    body = "## Measured cost\n\n```\n    ```\n- cost: unmeasured\n```\n" + EVIDENCE
    check_flag(_unmeasured(body), "unmeasured", expected=False)


def test_a_closer_indented_three_spaces_still_closes_the_block() -> None:
    body = "## Measured cost\n\n```\nexample\n   ```\n- cost: unmeasured\n"
    check_flag(_unmeasured(body), "unmeasured", expected=True)


def test_inline_code_with_three_backticks_does_not_open_a_fence() -> None:
    body = "## Measured cost\n\n```example```\n- cost: unmeasured\n"
    check_flag(_unmeasured(body), "unmeasured", expected=True)


def test_a_backtick_fence_with_an_info_string_still_opens() -> None:
    body = "## Measured cost\n\n```markdown\n- cost: unmeasured\n```\n" + EVIDENCE
    check_flag(_unmeasured(body), "unmeasured", expected=False)
