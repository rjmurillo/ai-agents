"""Tests for wv_capture.py on a Claude Code stream: served models, tokens, errors, bad input.

Streams are built by hand. No live call, no network.
"""

from __future__ import annotations

import copy

from evals.workflow_value import wv_capture as cap
from tests.evals.workflow_value_capture_support import INIT, RESULT, SONNET, _stream, _text
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def test_second_model_in_usage_is_served() -> None:
    result = copy.deepcopy(RESULT)
    result["modelUsage"]["claude-haiku-5"] = {"inputTokens": 1}
    facts = cap.parse_claude(_stream(_text("hi"), result))
    verify_equal(facts.served_models, [SONNET, "claude-haiku-5"])


def test_second_model_in_assistant_event_is_served() -> None:
    facts = cap.parse_claude(_stream(_text("a"), _text("b", model="gpt-6.2-sol"), RESULT))
    verify_equal(facts.served_models, [SONNET, "gpt-6.2-sol"])


def test_synthetic_model_is_ignored() -> None:
    facts = cap.parse_claude(_stream(_text("a", model="<synthetic>"), RESULT))
    verify_equal(facts.served_models, [SONNET])


def test_tokens_sum_four_parts_over_all_models() -> None:
    result = copy.deepcopy(RESULT)
    result["modelUsage"]["other"] = {
        "inputTokens": 1,
        "outputTokens": 2,
        "cacheReadInputTokens": 3,
        "cacheCreationInputTokens": 4,
    }
    facts = cap.parse_claude(_stream(result))
    verify_equal(
        facts.token_parts,
        {
            "input": 7,
            "output": 12,
            "cache_read": 103,
            "cache_creation": 54,
        },
    )
    verify_equal(facts.tokens, 176)


def test_single_model_tokens() -> None:
    facts = cap.parse_claude(_stream(INIT, RESULT))
    verify_equal(facts.tokens, 166)
    verify_equal(facts.completed, expected=True)
    verify(facts.error is None)
    verify_equal((facts.turns, facts.cost_usd), (3, 0.1))


def test_stream_without_result_has_no_tokens_and_is_incomplete() -> None:
    facts = cap.parse_claude(_stream(INIT, _text("working")))
    verify(facts.tokens is None)
    verify_equal(facts.completed, expected=False)
    verify(facts.turns is None)
    verify(facts.cost_usd is None)


def test_result_without_usage_keeps_tokens_none() -> None:
    facts = cap.parse_claude(_stream({"type": "result", "is_error": False}))
    verify(facts.tokens is None)
    verify_equal(facts.completed, expected=True)


def test_error_result_sets_error_and_incomplete() -> None:
    event = {"type": "result", "is_error": True, "subtype": "error_max_turns"}
    facts = cap.parse_claude(_stream(event))
    verify_equal(facts.error, "error_max_turns")
    verify_equal(facts.completed, expected=False)


def test_error_result_without_subtype_says_error() -> None:
    facts = cap.parse_claude(_stream({"type": "result", "is_error": True}))
    verify_equal(facts.error, "error")


def test_listed_counts() -> None:
    facts = cap.parse_claude(_stream(INIT))
    verify_equal(facts.listed_toolkit_skills, 2)
    verify_equal(facts.listed_other_skills, 1)
    verify_equal(facts.listed_agents, 1)
    verify_equal(facts.session, "s1")
    verify_equal(facts.cli_version, "2.1.346")
    verify_equal(facts.memory_paths, ["/x/memory/"])


def test_memory_paths_as_list_drops_empty_values() -> None:
    init = {**INIT, "memory_paths": ["/a/", "", "/b/"]}
    verify_equal(cap.parse_claude(_stream(init)).memory_paths, ["/a/", "/b/"])


def test_bad_init_fields_are_tolerated() -> None:
    init = {"type": "system", "subtype": "init", "skills": "oops", "memory_paths": 5}
    facts = cap.parse_claude(_stream(init))
    verify_equal((facts.listed_toolkit_skills, facts.listed_other_skills), (0, 0))
    verify(facts.session is None)
    verify_equal(facts.memory_paths, [])


def test_non_json_and_non_object_lines_are_skipped() -> None:
    text = _stream("not json", "", "[1, 2]", "{broken", INIT, "tail garbage", RESULT)
    facts = cap.parse_claude(text)
    verify_equal(facts.session, "s1")
    verify_equal(facts.tokens, 166)
