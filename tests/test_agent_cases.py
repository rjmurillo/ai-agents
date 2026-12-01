"""Tests for tests/agent_cases.py, the loader over the converted agent case tree."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from tests.agent_cases import (
    AgentCaseError,
    find_agent_case,
    list_agents,
    load_agent_cases,
    load_case,
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts" / "eval"))
_SPEC = importlib.util.spec_from_file_location(
    "convert_agent_scenarios_for_cases", _REPO / "scripts" / "eval" / "convert_agent_scenarios.py"
)
if not (_SPEC and _SPEC.loader):
    _MSG = "cannot load scripts/eval/convert_agent_scenarios.py"
    raise ImportError(_MSG)
conv = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(conv)

AGENT_COUNT = 11
SCENARIO_TOTAL = 119


def _write_tree(tmp_path: Path, rows: list[dict[str, Any]], agent: str = "qa") -> Path:
    """Convert *rows* with the real converter into a case tree under *tmp_path*."""
    cases = [conv.convert_verdict(agent, row) for row in rows]
    out = tmp_path / "agents"
    conv.write_cases(cases, out)
    return out


def _row(sid: str = "S1", **over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": sid,
        "desc": "a desc",
        "input": "line one\nline two",
        "rationale": "why",
        "verdict_options": ["A", "B"],
        "expected_verdict": "A",
    }
    return {**base, **over}


def _archive_rows() -> dict[str, dict[str, dict[str, Any]]]:
    rows: dict[str, dict[str, dict[str, Any]]] = {}
    for name, agent in conv.SOURCES.items():
        path = _REPO / conv.ARCHIVE_DIR / name
        for row in json.loads(path.read_text(encoding="utf-8"))["scenarios"]:
            rows.setdefault(agent, {})[row["id"]] = row
    return rows


def test_every_agent_directory_is_listed() -> None:
    assert len(list_agents()) == AGENT_COUNT
    assert set(list_agents()) == set(conv.SOURCES.values())


def test_the_loader_returns_every_archived_scenario_field_for_field() -> None:
    archived = _archive_rows()
    total = 0
    for agent, rows in archived.items():
        loaded = {c["id"]: c for c in load_agent_cases(agent)}
        assert set(loaded) == set(rows), agent
        for sid, row in rows.items():
            total += 1
            case = loaded[sid]
            for key in ("desc", "input", "expected_verdict", "verdict_options"):
                assert case[key] == row[key], f"{agent}/{sid} {key}"
            assert case["rationale"] == row["rationale"].strip(), f"{agent}/{sid} rationale"
            assert case.get("expected_reason_contains") == row.get("expected_reason_contains")
    assert total == SCENARIO_TOTAL


def test_a_case_without_a_reason_grader_has_no_reason_key(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    assert "expected_reason_contains" not in find_agent_case("qa", "S1", root)


def test_regex_special_characters_round_trip(tmp_path: Path) -> None:
    reason = "a.b (c) [d] {e} |f| ^g$ h*i+j?k \\ l/m"
    root = _write_tree(tmp_path, [_row(expected_reason_contains=reason)])
    assert find_agent_case("qa", "S1", root)["expected_reason_contains"] == reason


def test_other_hint_line_does_not_leak_into_the_options(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row(verdict_options=["A", "OTHER"])])
    assert find_agent_case("qa", "S1", root)["verdict_options"] == ["A", "OTHER"]


def test_an_undeclared_option_list_reads_back_as_expected_plus_other(tmp_path: Path) -> None:
    row = _row()
    del row["verdict_options"]
    root = _write_tree(tmp_path, [row])
    assert find_agent_case("qa", "S1", root)["verdict_options"] == ["A", "OTHER"]


def test_cases_come_back_ordered_by_directory_name(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row("S2"), _row("S1")])
    assert [c["id"] for c in load_agent_cases("qa", root)] == ["S1", "S2"]


def test_crlf_files_load(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    prompt = root / "qa" / "verdict-S1" / "prompt.md"
    prompt.write_bytes(prompt.read_bytes().replace(b"\n", b"\r\n"))
    assert find_agent_case("qa", "S1", root)["input"] == "line one\nline two"


def test_an_agent_without_cases_fails(tmp_path: Path) -> None:
    (tmp_path / "ghost").mkdir()
    with pytest.raises(AgentCaseError, match="no verdict-"):
        load_agent_cases("ghost", tmp_path)


def test_an_unknown_case_id_fails_with_the_count(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    with pytest.raises(AgentCaseError, match=r"exactly one case 'S9'; found 0"):
        find_agent_case("qa", "S9", root)


def test_a_missing_prompt_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    (root / "qa" / "verdict-S1" / "prompt.md").unlink()
    with pytest.raises(AgentCaseError, match="no prompt.md"):
        load_case(root / "qa" / "verdict-S1")


def test_a_prompt_without_frontmatter_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    (root / "qa" / "verdict-S1" / "prompt.md").write_text("no head", encoding="utf-8")
    with pytest.raises(AgentCaseError, match="no frontmatter"):
        load_case(root / "qa" / "verdict-S1")


def test_a_prompt_outside_the_verdict_framing_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    prompt = root / "qa" / "verdict-S1" / "prompt.md"
    text = prompt.read_text(encoding="utf-8")
    prompt.write_text(text.replace("Context:", "Background:"), encoding="utf-8")
    with pytest.raises(AgentCaseError, match="verdict framing"):
        load_case(root / "qa" / "verdict-S1")


def test_a_missing_verdict_grader_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    (root / "qa" / "verdict-S1" / "graders" / "verdict-label.md").unlink()
    with pytest.raises(AgentCaseError, match="verdict-label"):
        load_case(root / "qa" / "verdict-S1")


def test_a_verdict_grader_with_another_pattern_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    grader = root / "qa" / "verdict-S1" / "graders" / "verdict-label.md"
    grader.write_text('---\ntype: "regex"\npattern: "anything"\n---\n', encoding="utf-8")
    with pytest.raises(AgentCaseError, match="not a verdict pattern"):
        load_case(root / "qa" / "verdict-S1")


def test_a_grader_without_a_pattern_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row(expected_reason_contains="x")])
    grader = root / "qa" / "verdict-S1" / "graders" / "reason-contains.md"
    grader.write_text('---\ntype: "regex"\n---\n', encoding="utf-8")
    with pytest.raises(AgentCaseError, match="no regex pattern"):
        load_case(root / "qa" / "verdict-S1")


def test_a_name_that_disagrees_with_the_directory_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    (root / "qa" / "verdict-S1").rename(root / "qa" / "verdict-S7")
    with pytest.raises(AgentCaseError, match="does not match directory"):
        load_case(root / "qa" / "verdict-S7")


def test_list_agents_skips_underscore_directories_and_loose_files(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    (root / "_trust" / "verdict-S1").mkdir(parents=True)
    (root / "run.py").write_text("x", encoding="utf-8")
    (root / "empty").mkdir()
    assert list_agents(root) == ["qa"]


def test_list_agents_of_a_missing_tree_is_empty(tmp_path: Path) -> None:
    assert list_agents(tmp_path / "nowhere") == []
