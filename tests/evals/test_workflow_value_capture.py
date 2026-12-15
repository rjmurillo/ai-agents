"""Tests for evals/workflow-value/wv_capture.py.

Streams are built by hand. Skill activation must come from tool events, never
from assistant text. No live call, no network.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow-value"
SONNET = "claude-sonnet-5-5"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"wv_capture_test_{name}", EVAL_DIR / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses looks the module up by name
    spec.loader.exec_module(module)
    return module


cap = _load("wv_capture")


def _stream(*events: Any) -> str:
    return "\n".join(e if isinstance(e, str) else json.dumps(e) for e in events)


INIT: dict[str, Any] = {
    "type": "system",
    "subtype": "init",
    "session_id": "s1",
    "claude_code_version": "2.1.346",
    "skills": ["project-toolkit:pr", "project-toolkit:plan", "init"],
    "agents": ["project-toolkit:analyst", "general-purpose"],
    "memory_paths": {"auto": "/x/memory/"},
}
RESULT: dict[str, Any] = {
    "type": "result",
    "is_error": False,
    "num_turns": 3,
    "total_cost_usd": 0.1,
    "modelUsage": {
        SONNET: {
            "inputTokens": 6,
            "outputTokens": 10,
            "cacheReadInputTokens": 100,
            "cacheCreationInputTokens": 50,
        }
    },
}


def _use(tool_id: str, name: str, args: dict[str, Any], model: str = SONNET) -> dict[str, Any]:
    block = {"type": "tool_use", "id": tool_id, "name": name, "input": args}
    return {"type": "assistant", "message": {"model": model, "content": [block]}}


def _skill(tool_id: str, skill: str) -> dict[str, Any]:
    return _use(tool_id, "Skill", {"skill": skill})


def _answer(tool_id: str, content: Any = "Launching skill", error: bool = False) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": tool_id, "is_error": error, "content": content}
    return {"type": "user", "message": {"content": [block]}}


def _text(text: str, model: str = SONNET) -> dict[str, Any]:
    block = {"type": "text", "text": text}
    return {"type": "assistant", "message": {"model": model, "content": [block]}}


class TestClaudeSkills:
    def test_normal_result_starts_skill_without_prefix(self) -> None:
        facts = cap.parse_claude(_stream(INIT, _skill("t1", "project-toolkit:pr"), _answer("t1")))
        assert facts.started_skills() == ["pr"]
        assert facts.skill_calls == [{"skill": "pr", "ok": True, "result": "Launching skill"}]

    def test_leading_slash_and_prefix_are_stripped(self) -> None:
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
        assert facts.started_skills() == ["plan", "build", "review"]

    def test_repeated_skill_is_listed_once_in_order(self) -> None:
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
        assert facts.started_skills() == ["pr", "plan"]
        assert len(facts.skill_calls) == 3

    def test_refused_call_is_recorded_not_started(self) -> None:
        refusal = "Skill project-toolkit:pr cannot be used with Skill tool due to disable-model"
        facts = cap.parse_claude(
            _stream(INIT, _skill("t1", "project-toolkit:pr"), _answer("t1", refusal, error=True))
        )
        assert facts.started_skills() == []
        assert facts.skill_calls[0]["skill"] == "pr"
        assert facts.skill_calls[0]["ok"] is False
        assert "disable-model" in facts.skill_calls[0]["result"]

    def test_result_text_is_cut_to_200_characters(self) -> None:
        facts = cap.parse_claude(_stream(_skill("t1", "pr"), _answer("t1", "z" * 500)))
        assert facts.skill_calls[0]["result"] == "z" * 200

    def test_list_content_joins_text_parts(self) -> None:
        parts = [{"type": "text", "text": "one"}, {"type": "text", "text": "two"}, "junk"]
        facts = cap.parse_claude(_stream(_skill("t1", "pr"), _answer("t1", parts)))
        assert facts.skill_calls[0]["result"] == "one two"

    def test_call_without_result_stays_ok(self) -> None:
        facts = cap.parse_claude(_stream(_skill("t1", "pr")))
        assert facts.skill_calls[0]["ok"] is True

    def test_unrelated_tool_result_leaves_skill_call_alone(self) -> None:
        facts = cap.parse_claude(
            _stream(_skill("t1", "pr"), _answer("zzz", "boom", error=True), _answer("t1"))
        )
        assert facts.skill_calls[0]["ok"] is True

    def test_no_skill_call_gives_empty_started(self) -> None:
        facts = cap.parse_claude(_stream(INIT, _use("t1", "Bash", {"command": "ls"}), RESULT))
        assert facts.started_skills() == []
        assert facts.skill_calls == []

    def test_assistant_text_never_starts_a_skill(self) -> None:
        facts = cap.parse_claude(_stream(INIT, _text("I will use the pr skill now."), RESULT))
        assert facts.started_skills() == []
        assert facts.skill_calls == []
        assert facts.skill_reads == []

    def test_agent_and_task_calls_are_recorded_bare(self) -> None:
        facts = cap.parse_claude(
            _stream(
                _use("a", "Agent", {"subagent_type": "project-toolkit:analyst"}),
                _use("b", "Task", {"subagent_type": "general-purpose"}),
            )
        )
        assert facts.agent_calls == ["analyst", "general-purpose"]
        assert facts.tool_calls == 2


class TestClaudePaths:
    def test_read_of_reference_records_reference(self) -> None:
        path = "/p/skills/pr/references/babysit.md"
        facts = cap.parse_claude(_stream(_use("r", "Read", {"file_path": path})))
        assert facts.references == ["pr/babysit"]
        assert facts.skill_reads == []

    def test_bash_cat_of_skill_file_is_a_direct_read(self) -> None:
        command = "cat /p/skills/review/SKILL.md"
        facts = cap.parse_claude(_stream(_use("b", "Bash", {"command": command})))
        assert facts.skill_reads == ["review"]
        assert facts.commands == [command]
        assert facts.started_skills() == []

    def test_read_of_skill_file_is_a_direct_read(self) -> None:
        facts = cap.parse_claude(
            _stream(_use("r", "Read", {"file_path": "/p/skills/a-b/SKILL.md"}))
        )
        assert facts.skill_reads == ["a-b"]

    def test_system_skill_path_is_ignored(self) -> None:
        path = "/home/u/.codex/skills/.system/imagegen/SKILL.md"
        facts = cap.parse_claude(_stream(_use("r", "Read", {"file_path": path})))
        assert facts.skill_reads == []


class TestClaudeModelsAndTokens:
    def test_second_model_in_usage_is_served(self) -> None:
        result = json.loads(json.dumps(RESULT))
        result["modelUsage"]["claude-haiku-5"] = {"inputTokens": 1}
        facts = cap.parse_claude(_stream(_text("hi"), result))
        assert facts.served_models == [SONNET, "claude-haiku-5"]

    def test_second_model_in_assistant_event_is_served(self) -> None:
        facts = cap.parse_claude(_stream(_text("a"), _text("b", model="gpt-6.2-sol"), RESULT))
        assert facts.served_models == [SONNET, "gpt-6.2-sol"]

    def test_synthetic_model_is_ignored(self) -> None:
        facts = cap.parse_claude(_stream(_text("a", model="<synthetic>"), RESULT))
        assert facts.served_models == [SONNET]

    def test_tokens_sum_four_parts_over_all_models(self) -> None:
        result = json.loads(json.dumps(RESULT))
        result["modelUsage"]["other"] = {
            "inputTokens": 1,
            "outputTokens": 2,
            "cacheReadInputTokens": 3,
            "cacheCreationInputTokens": 4,
        }
        facts = cap.parse_claude(_stream(result))
        assert facts.token_parts == {
            "input": 7,
            "output": 12,
            "cache_read": 103,
            "cache_creation": 54,
        }
        assert facts.tokens == 176

    def test_single_model_tokens(self) -> None:
        facts = cap.parse_claude(_stream(INIT, RESULT))
        assert facts.tokens == 166
        assert facts.completed is True
        assert facts.error is None
        assert (facts.turns, facts.cost_usd) == (3, 0.1)

    def test_stream_without_result_has_no_tokens_and_is_incomplete(self) -> None:
        facts = cap.parse_claude(_stream(INIT, _text("working")))
        assert facts.tokens is None
        assert facts.completed is False
        assert facts.turns is None
        assert facts.cost_usd is None

    def test_result_without_usage_keeps_tokens_none(self) -> None:
        facts = cap.parse_claude(_stream({"type": "result", "is_error": False}))
        assert facts.tokens is None
        assert facts.completed is True

    def test_error_result_sets_error_and_incomplete(self) -> None:
        event = {"type": "result", "is_error": True, "subtype": "error_max_turns"}
        facts = cap.parse_claude(_stream(event))
        assert facts.error == "error_max_turns"
        assert facts.completed is False

    def test_error_result_without_subtype_says_error(self) -> None:
        facts = cap.parse_claude(_stream({"type": "result", "is_error": True}))
        assert facts.error == "error"


class TestClaudeInit:
    def test_listed_counts(self) -> None:
        facts = cap.parse_claude(_stream(INIT))
        assert facts.listed_toolkit_skills == 2
        assert facts.listed_other_skills == 1
        assert facts.listed_agents == 1
        assert facts.session == "s1"
        assert facts.cli_version == "2.1.346"
        assert facts.memory_paths == ["/x/memory/"]

    def test_memory_paths_as_list_drops_empty_values(self) -> None:
        init = {**INIT, "memory_paths": ["/a/", "", "/b/"]}
        assert cap.parse_claude(_stream(init)).memory_paths == ["/a/", "/b/"]

    def test_bad_init_fields_are_tolerated(self) -> None:
        init = {"type": "system", "subtype": "init", "skills": "oops", "memory_paths": 5}
        facts = cap.parse_claude(_stream(init))
        assert (facts.listed_toolkit_skills, facts.listed_other_skills) == (0, 0)
        assert facts.session is None
        assert facts.memory_paths == []

    def test_non_json_and_non_object_lines_are_skipped(self) -> None:
        text = _stream("not json", "", "[1, 2]", "{broken", INIT, "tail garbage", RESULT)
        facts = cap.parse_claude(text)
        assert facts.session == "s1"
        assert facts.tokens == 166


PLAN_READ = {
    "type": "item.completed",
    "item": {
        "type": "command_execution",
        "command": "/usr/bin/zsh -lc 'cat /h/plugins/cache/ai-agents/project-toolkit/1.0.0/"
        "skills/plan/SKILL.md'",
    },
}
DONE = {
    "type": "turn.completed",
    "usage": {"input_tokens": 1000, "cached_input_tokens": 400, "output_tokens": 50},
}


class TestCodex:
    def test_reading_toolkit_skill_file_starts_skill(self) -> None:
        facts = cap.parse_codex(_stream({"type": "thread.started", "thread_id": "th1"}, PLAN_READ))
        assert facts.started_skills() == ["plan"]
        assert facts.session == "th1"
        assert facts.tool_calls == 1

    def test_system_skill_read_starts_nothing(self) -> None:
        command = "cat /home/u/.codex/skills/.system/imagegen/SKILL.md"
        event = {
            "type": "item.completed",
            "item": {"type": "command_execution", "command": command},
        }
        assert cap.parse_codex(_stream(event)).started_skills() == []

    def test_reference_read_is_recorded(self) -> None:
        command = "sed -n 1,40p /p/skills/pr/references/babysit.md"
        event = {
            "type": "item.completed",
            "item": {"type": "command_execution", "command": command},
        }
        facts = cap.parse_codex(_stream(event))
        assert facts.references == ["pr/babysit"]
        assert facts.started_skills() == []

    def test_tokens_count_cached_once(self) -> None:
        facts = cap.parse_codex(_stream(DONE))
        assert facts.token_parts == {
            "input": 600,
            "output": 50,
            "cache_read": 400,
            "cache_creation": 0,
        }
        assert facts.tokens == 1050
        assert facts.completed is True
        assert facts.turns == 1
        assert facts.served_models == []

    def test_two_turns_accumulate(self) -> None:
        second = {"type": "turn.completed", "usage": {"input_tokens": 200, "output_tokens": 10}}
        facts = cap.parse_codex(_stream(DONE, second))
        assert facts.tokens == 1260
        assert facts.turns == 2

    def test_cache_write_tokens_are_added(self) -> None:
        usage = {"input_tokens": 100, "cached_input_tokens": 0, "cache_write_input_tokens": 7}
        facts = cap.parse_codex(_stream({"type": "turn.completed", "usage": usage}))
        assert facts.token_parts["cache_creation"] == 7
        assert facts.tokens == 107

    def test_failed_turn_sets_error_and_incomplete(self) -> None:
        failed = {"type": "turn.failed", "error": {"message": "out of credits"}}
        facts = cap.parse_codex(_stream(failed))
        assert facts.error == "out of credits"
        assert facts.completed is False
        assert facts.tokens is None

    def test_failure_after_completed_turn_clears_completed(self) -> None:
        failed = {"type": "turn.failed", "error": {"message": "late"}}
        facts = cap.parse_codex(_stream(DONE, failed))
        assert facts.completed is False
        assert facts.tokens == 1050

    def test_top_level_error_event_uses_its_message(self) -> None:
        facts = cap.parse_codex(_stream({"type": "error", "message": "boom"}))
        assert facts.error == "boom"

    def test_no_completed_turn_leaves_tokens_none(self) -> None:
        facts = cap.parse_codex(_stream({"type": "thread.started", "thread_id": "th1"}, PLAN_READ))
        assert facts.tokens is None
        assert facts.turns is None
        assert facts.completed is False

    def test_agent_message_naming_a_skill_starts_nothing(self) -> None:
        text = "I will read skills/plan/SKILL.md and use the plan skill."
        event = {"type": "item.completed", "item": {"type": "agent_message", "text": text}}
        facts = cap.parse_codex(_stream(event))
        assert facts.started_skills() == []
        assert facts.skill_reads == []
        assert facts.tool_calls == 0

    def test_other_item_kinds_count_as_tool_calls(self) -> None:
        kinds = ["file_change", "mcp_tool_call", "web_search"]
        items = [{"type": "item.completed", "item": {"type": k}} for k in kinds]
        collab = {"type": "item.completed", "item": {"type": "collab_tool_call", "tool": "spawn"}}
        facts = cap.parse_codex(_stream(*items, collab))
        assert facts.tool_calls == 4
        assert facts.agent_calls == ["spawn"]


def _rollout(text: str) -> str:
    line = {"type": "response_item", "payload": {"content": [{"type": "input_text", "text": text}]}}
    return json.dumps(line)


LISTING = "\n".join(
    [
        "<skills_instructions>",
        "- `r0` = `/root/a/skills`",
        "- `r1` = `/root/b/skills`",
        "- plan: Plan work. (file: r0/plan/SKILL.md)",
        "- pr: Pull requests. (file: r0/pr/SKILL.md)",
        "- other: Elsewhere. (file: r1/other/SKILL.md)",
        "</skills_instructions>",
    ]
)


class TestCodexListing:
    def test_counts_split_under_plugin_root_and_elsewhere(self) -> None:
        got = cap.read_codex_listing(_rollout(LISTING), "/root/a")
        assert got == {"roots": ["/root/a/skills", "/root/b/skills"], "toolkit": 2, "other": 1}

    def test_no_plugin_root_counts_everything_as_other(self) -> None:
        got = cap.read_codex_listing(_rollout(LISTING), None)
        assert (got["toolkit"], got["other"]) == (0, 3)

    def test_empty_rollout_gives_zero_counts_and_no_roots(self) -> None:
        assert cap.read_codex_listing("", "/root/a") == {"roots": [], "toolkit": 0, "other": 0}

    def test_rollout_without_listing_text_gives_zero(self) -> None:
        got = cap.read_codex_listing(_rollout("hello"), "/root/a")
        assert got == {"roots": [], "toolkit": 0, "other": 0}

    def test_skill_with_unknown_alias_counts_as_other(self) -> None:
        text = "<skills_instructions>\n- x: y (file: r9/x/SKILL.md)\n</skills_instructions>"
        got = cap.read_codex_listing(_rollout(text), "/root/a")
        assert (got["toolkit"], got["other"]) == (0, 1)

    def test_sibling_folder_with_shared_prefix_is_not_under_root(self) -> None:
        text = "\n".join(
            [
                "<skills_instructions>",
                "- `r0` = `/root/ab/skills`",
                "- x: y (file: r0/x/SKILL.md)",
                "</skills_instructions>",
            ]
        )
        got = cap.read_codex_listing(_rollout(text), "/root/a")
        assert (got["toolkit"], got["other"]) == (0, 1)
