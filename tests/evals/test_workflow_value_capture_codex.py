"""Tests for wv_capture.py on a Codex stream and on the rollout listing of skills.

Streams are built by hand. No live call, no network.
"""

from __future__ import annotations

import json

from evals.workflow_value import wv_capture as cap
from tests.evals.workflow_value_capture_support import _stream
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

PLAN_READ = {
    "type": "item.completed",
    "item": {
        "type": "command_execution",
        "command": "/usr/bin/zsh -lc 'cat /h/plugins/cache/ai-agents/project-toolkit/1.0.0/"
        "skills/plan/SKILL.md'",
        "exit_code": 0,
    },
}
DONE = {
    "type": "turn.completed",
    "usage": {"input_tokens": 1000, "cached_input_tokens": 400, "output_tokens": 50},
}


def test_reading_toolkit_skill_file_starts_skill() -> None:
    facts = cap.parse_codex(_stream({"type": "thread.started", "thread_id": "th1"}, PLAN_READ))
    verify_equal(facts.started_skills(), ["plan"])
    verify_equal(facts.session, "th1")
    verify_equal(facts.tool_calls, 1)


def test_system_skill_read_starts_nothing() -> None:
    command = "cat /home/u/.codex/skills/.system/imagegen/SKILL.md"
    event = {
        "type": "item.completed",
        "item": {"type": "command_execution", "command": command},
    }
    verify_equal(cap.parse_codex(_stream(event)).started_skills(), [])


def test_reference_read_is_recorded() -> None:
    command = "sed -n 1,40p /p/skills/pr/references/babysit.md"
    event = {
        "type": "item.completed",
        "item": {"type": "command_execution", "command": command},
    }
    facts = cap.parse_codex(_stream(event))
    verify_equal(facts.references, ["pr/babysit"])
    verify_equal(facts.started_skills(), [])


def test_tokens_count_cached_once() -> None:
    facts = cap.parse_codex(_stream(DONE))
    verify_equal(
        facts.token_parts,
        {
            "input": 600,
            "output": 50,
            "cache_read": 400,
            "cache_creation": 0,
        },
    )
    verify_equal(facts.tokens, 1050)
    verify_equal(facts.completed, expected=True)
    verify_equal(facts.turns, 1)
    verify_equal(facts.served_models, [])


def test_two_turns_accumulate() -> None:
    second = {"type": "turn.completed", "usage": {"input_tokens": 200, "output_tokens": 10}}
    facts = cap.parse_codex(_stream(DONE, second))
    verify_equal(facts.tokens, 1260)
    verify_equal(facts.turns, 2)


def test_cache_write_tokens_are_added() -> None:
    usage = {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_input_tokens": 7}
    facts = cap.parse_codex(_stream({"type": "turn.completed", "usage": usage}))
    verify_equal(facts.token_parts["cache_creation"], 7)
    verify_equal(facts.tokens, 107)


def test_failed_turn_sets_error_and_incomplete() -> None:
    failed = {"type": "turn.failed", "error": {"message": "out of credits"}}
    facts = cap.parse_codex(_stream(failed))
    verify_equal(facts.error, "out of credits")
    verify_equal(facts.completed, expected=False)
    verify(facts.tokens is None)


def test_failure_after_completed_turn_clears_completed() -> None:
    failed = {"type": "turn.failed", "error": {"message": "late"}}
    facts = cap.parse_codex(_stream(DONE, failed))
    verify_equal(facts.completed, expected=False)
    verify_equal(facts.tokens, 1050)


def test_top_level_error_event_uses_its_message() -> None:
    facts = cap.parse_codex(_stream({"type": "error", "message": "boom"}))
    verify_equal(facts.error, "boom")


def test_no_completed_turn_leaves_tokens_none() -> None:
    facts = cap.parse_codex(_stream({"type": "thread.started", "thread_id": "th1"}, PLAN_READ))
    verify(facts.tokens is None)
    verify(facts.turns is None)
    verify_equal(facts.completed, expected=False)


def test_agent_message_naming_a_skill_starts_nothing() -> None:
    text = "I will read skills/plan/SKILL.md and use the plan skill."
    event = {"type": "item.completed", "item": {"type": "agent_message", "text": text}}
    facts = cap.parse_codex(_stream(event))
    verify_equal(facts.started_skills(), [])
    verify_equal(facts.skill_reads, [])
    verify_equal(facts.tool_calls, 0)


def test_other_item_kinds_count_as_tool_calls() -> None:
    kinds = ["file_change", "mcp_tool_call", "web_search"]
    items = [{"type": "item.completed", "item": {"type": k}} for k in kinds]
    collab = {"type": "item.completed", "item": {"type": "collab_tool_call", "tool": "spawn"}}
    facts = cap.parse_codex(_stream(*items, collab))
    verify_equal(facts.tool_calls, 4)
    verify_equal(facts.agent_calls, ["spawn"])


def _rollout(text: str) -> str:
    line = {"type": "response_item", "payload": {"content": [{"type": "input_text", "text": text}]}}
    return json.dumps(line)


LISTING = (
    "<skills_instructions>\n"
    "- `r0` = `/root/a/skills`\n"
    "- `r1` = `/root/b/skills`\n"
    "- plan: Plan work. (file: r0/plan/SKILL.md)\n"
    "- pr: Pull requests. (file: r0/pr/SKILL.md)\n"
    "- other: Elsewhere. (file: r1/other/SKILL.md)\n"
    "</skills_instructions>"
)


def test_counts_split_under_plugin_root_and_elsewhere() -> None:
    got = cap.read_codex_listing(_rollout(LISTING), "/root/a")
    verify_equal(got, {"roots": ["/root/a/skills", "/root/b/skills"], "toolkit": 2, "other": 1})


def test_no_plugin_root_counts_everything_as_other() -> None:
    got = cap.read_codex_listing(_rollout(LISTING), None)
    verify_equal((got["toolkit"], got["other"]), (0, 3))


def test_empty_rollout_gives_zero_counts_and_no_roots() -> None:
    verify_equal(cap.read_codex_listing("", "/root/a"), {"roots": [], "toolkit": 0, "other": 0})


def test_rollout_without_listing_text_gives_zero() -> None:
    got = cap.read_codex_listing(_rollout("hello"), "/root/a")
    verify_equal(got, {"roots": [], "toolkit": 0, "other": 0})


def test_skill_with_unknown_alias_counts_as_other() -> None:
    text = "<skills_instructions>\n- x: y (file: r9/x/SKILL.md)\n</skills_instructions>"
    got = cap.read_codex_listing(_rollout(text), "/root/a")
    verify_equal((got["toolkit"], got["other"]), (0, 1))


def test_sibling_folder_with_shared_prefix_is_not_under_root() -> None:
    text = (
        "<skills_instructions>\n"
        "- `r0` = `/root/ab/skills`\n"
        "- x: y (file: r0/x/SKILL.md)\n"
        "</skills_instructions>"
    )
    got = cap.read_codex_listing(_rollout(text), "/root/a")
    verify_equal((got["toolkit"], got["other"]), (0, 1))
