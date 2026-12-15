"""Tests for evals/workflow_value/wv_capture.py: Claude Code skill calls and direct reads.

Streams are built by hand. Skill activation must come from tool events, never
from assistant text. No live call, no network.
"""

from __future__ import annotations

from evals.workflow_value import wv_capture as cap
from tests.evals.workflow_value_capture_support import (
    INIT,
    RESULT,
    _answer,
    _skill,
    _stream,
    _text,
    _use,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def test_normal_result_starts_skill_without_prefix() -> None:
    facts = cap.parse_claude(_stream(INIT, _skill("t1", "project-toolkit:pr"), _answer("t1")))
    verify_equal(facts.started_skills(), ["pr"])
    verify_equal(facts.skill_calls, [{"skill": "pr", "ok": True, "result": "Launching skill"}])


def test_leading_slash_and_prefix_are_stripped() -> None:
    facts = cap.parse_claude(
        _stream(
            _skill("a", "/plan"),
            _answer("a"),
            _skill("b", "/project-toolkit:build"),
            _answer("b"),
            _skill("c", "review"),
            _answer("c"),
        )
    )
    verify_equal(facts.started_skills(), ["plan", "build", "review"])


def test_repeated_skill_is_listed_once_in_order() -> None:
    facts = cap.parse_claude(
        _stream(
            _skill("a", "pr"),
            _answer("a"),
            _skill("b", "plan"),
            _answer("b"),
            _skill("c", "project-toolkit:pr"),
            _answer("c"),
        )
    )
    verify_equal(facts.started_skills(), ["pr", "plan"])
    verify_equal(len(facts.skill_calls), 3)


def test_refused_call_is_recorded_not_started() -> None:
    refusal = "Skill project-toolkit:pr cannot be used with Skill tool due to disable-model"
    facts = cap.parse_claude(
        _stream(INIT, _skill("t1", "project-toolkit:pr"), _answer("t1", refusal, error=True))
    )
    verify_equal(facts.started_skills(), [])
    verify_equal(facts.skill_calls[0]["skill"], "pr")
    verify_equal(facts.skill_calls[0]["ok"], expected=False)
    verify("disable-model" in facts.skill_calls[0]["result"])


def test_result_text_is_cut_to_200_characters() -> None:
    facts = cap.parse_claude(_stream(_skill("t1", "pr"), _answer("t1", "z" * 500)))
    verify_equal(facts.skill_calls[0]["result"], "z" * 200)


def test_list_content_joins_text_parts() -> None:
    parts = [{"type": "text", "text": "one"}, {"type": "text", "text": "two"}, "junk"]
    facts = cap.parse_claude(_stream(_skill("t1", "pr"), _answer("t1", parts)))
    verify_equal(facts.skill_calls[0]["result"], "one two")


def test_call_without_result_stays_ok() -> None:
    facts = cap.parse_claude(_stream(_skill("t1", "pr")))
    verify_equal(facts.skill_calls[0]["ok"], expected=True)


def test_unrelated_tool_result_leaves_skill_call_alone() -> None:
    facts = cap.parse_claude(
        _stream(_skill("t1", "pr"), _answer("zzz", "boom", error=True), _answer("t1"))
    )
    verify_equal(facts.skill_calls[0]["ok"], expected=True)


def test_no_skill_call_gives_empty_started() -> None:
    facts = cap.parse_claude(_stream(INIT, _use("t1", "Bash", {"command": "ls"}), RESULT))
    verify_equal(facts.started_skills(), [])
    verify_equal(facts.skill_calls, [])


def test_assistant_text_never_starts_a_skill() -> None:
    facts = cap.parse_claude(_stream(INIT, _text("I will use the pr skill now."), RESULT))
    verify_equal(facts.started_skills(), [])
    verify_equal(facts.skill_calls, [])
    verify_equal(facts.skill_reads, [])


def test_agent_and_task_calls_are_recorded_bare() -> None:
    facts = cap.parse_claude(
        _stream(
            _use("a", "Agent", {"subagent_type": "project-toolkit:analyst"}),
            _use("b", "Task", {"subagent_type": "general-purpose"}),
        )
    )
    verify_equal(facts.agent_calls, ["analyst", "general-purpose"])
    verify_equal(facts.tool_calls, 2)


def test_read_of_reference_records_reference() -> None:
    path = "/p/skills/pr/references/babysit.md"
    facts = cap.parse_claude(_stream(_use("r", "Read", {"file_path": path})))
    verify_equal(facts.references, ["pr/babysit"])
    verify_equal(facts.skill_reads, [])


def test_bash_cat_of_skill_file_is_a_direct_read() -> None:
    command = "cat /p/skills/review/SKILL.md"
    facts = cap.parse_claude(_stream(_use("b", "Bash", {"command": command})))
    verify_equal(facts.skill_reads, ["review"])
    verify_equal(facts.commands, [command])
    verify_equal(facts.started_skills(), [])


def test_read_of_skill_file_is_a_direct_read() -> None:
    facts = cap.parse_claude(_stream(_use("r", "Read", {"file_path": "/p/skills/a-b/SKILL.md"})))
    verify_equal(facts.skill_reads, ["a-b"])


def test_system_skill_path_is_ignored() -> None:
    path = "/home/u/.codex/skills/.system/imagegen/SKILL.md"
    facts = cap.parse_claude(_stream(_use("r", "Read", {"file_path": path})))
    verify_equal(facts.skill_reads, [])
