"""Tests for tests/agent_cases.py, the loader over the converted agent case tree."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TypeVar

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
EXTRA_TOTAL = 32

_T = TypeVar("_T")
_Row = dict[str, str | list[str]]


def _expect(actual: _T, expected: _T, what: str) -> None:
    if actual != expected:
        pytest.fail(f"{what}: got {actual!r}, expected {expected!r}")


def _write_tree(tmp_path: Path, rows: list[_Row], agent: str = "qa") -> Path:
    """Convert *rows* with the real converter into a case tree under *tmp_path*.

    Returns:
        The root of the written case tree.
    """
    cases = [conv.convert_verdict(agent, row) for row in rows]
    out = tmp_path / "agents"
    conv.write_cases(cases, out)
    return out


def _row(sid: str = "S1", **over: str | list[str]) -> _Row:
    base: _Row = {
        "id": sid,
        "desc": "a desc",
        "input": "line one\nline two",
        "rationale": "why",
        "verdict_options": ["A", "B"],
        "expected_verdict": "A",
    }
    return base | over


def _rows(path: Path, agent: str, rows: dict[str, dict[str, _Row]]) -> int:
    scenarios = json.loads(path.read_text(encoding="utf-8"))["scenarios"]
    rows.setdefault(agent, {}).update({row["id"]: row for row in scenarios})
    return len(scenarios)


def _source_rows() -> tuple[dict[str, dict[str, _Row]], int, int]:
    """Every source row by agent and id: the frozen v1 archive, then the post-archive sources.

    Returns:
        The rows, the archived row count, and the post-archive row count.
    """
    rows: dict[str, dict[str, _Row]] = {}
    archived = sum(
        _rows(_REPO / conv.ARCHIVE_DIR / name, agent, rows) for name, agent in conv.SOURCES.items()
    )
    extra = sum(_rows(path, agent, rows) for path, agent in conv.extra_sources(_REPO).items())
    return rows, archived, extra


def test_every_agent_directory_is_listed() -> None:
    _expect(len(list_agents()), AGENT_COUNT, "agent count")
    _expect(set(list_agents()), set(conv.SOURCES.values()), "agent names")


def test_the_loader_returns_every_archived_scenario_field_for_field() -> None:
    sources, archived, extra = _source_rows()
    retired = conv.retired_cases(_REPO)
    # Strict equality per agent: the tree holds exactly the archive plus the post-archive sources,
    # less the retired cases, so a case with no source (or an active source with no case) fails
    # here and in `--check`.
    for agent, every in sources.items():
        rows = {s: r for s, r in every.items() if f"{agent}/verdict-{s}" not in retired}
        loaded = {c["id"]: c for c in load_agent_cases(agent)}
        _expect(sorted(loaded), sorted(rows), f"{agent} case ids")
        for sid, row in rows.items():
            case = loaded[sid]
            for key in ("desc", "input", "expected_verdict", "verdict_options"):
                _expect(case[key], row[key], f"{agent}/{sid} {key}")
            _expect(case["rationale"], str(row["rationale"]).strip(), f"{agent}/{sid} rationale")
            _expect(
                case.get("expected_reason_contains"),
                row.get("expected_reason_contains"),
                f"{agent}/{sid} expected_reason_contains",
            )
    _expect(archived, SCENARIO_TOTAL, "archived scenario total")
    _expect(extra, EXTRA_TOTAL, "post-archive scenario total")


def test_a_case_without_a_reason_grader_has_no_reason_key(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    if "expected_reason_contains" in find_agent_case("qa", "S1", root):
        pytest.fail("a case with no reason-contains grader carries expected_reason_contains")


def test_regex_special_characters_round_trip(tmp_path: Path) -> None:
    reason = "a.b (c) [d] {e} |f| ^g$ h*i+j?k \\ l/m"
    root = _write_tree(tmp_path, [_row(expected_reason_contains=reason)])
    case = find_agent_case("qa", "S1", root)
    _expect(case.get("expected_reason_contains"), reason, "expected_reason_contains")


def test_other_hint_line_does_not_leak_into_the_options(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row(verdict_options=["A", "OTHER"])])
    _expect(find_agent_case("qa", "S1", root)["verdict_options"], ["A", "OTHER"], "options")


def test_an_undeclared_option_list_reads_back_as_expected_plus_other(tmp_path: Path) -> None:
    row = _row()
    del row["verdict_options"]
    root = _write_tree(tmp_path, [row])
    _expect(find_agent_case("qa", "S1", root)["verdict_options"], ["A", "OTHER"], "options")


def test_cases_come_back_ordered_by_directory_name(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row("S2"), _row("S1")])
    _expect([c["id"] for c in load_agent_cases("qa", root)], ["S1", "S2"], "case order")


def test_crlf_files_load(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    prompt = root / "qa" / "verdict-S1" / "prompt.md"
    prompt.write_bytes(prompt.read_bytes().replace(b"\n", b"\r\n"))
    _expect(find_agent_case("qa", "S1", root)["input"], "line one\nline two", "input")


def test_an_agent_without_cases_fails(tmp_path: Path) -> None:
    (tmp_path / "ghost").mkdir()
    with pytest.raises(AgentCaseError, match="no verdict-"):
        load_agent_cases("ghost", tmp_path)


def test_an_unknown_case_id_fails_with_the_count(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    with pytest.raises(AgentCaseError, match=r"exactly one case 'S9'; found 0"):
        find_agent_case("qa", "S9", root)


def test_the_error_names_the_path_at_fault(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    with pytest.raises(AgentCaseError) as caught:
        find_agent_case("qa", "S9", root)
    _expect(caught.value.where, root / "qa", "where")
    if not str(caught.value).startswith(f"{root / 'qa'}: "):
        pytest.fail(f"message does not start with the path: {caught.value}")


def test_a_missing_prompt_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row()])
    (root / "qa" / "verdict-S1" / "prompt.md").unlink()
    with pytest.raises(AgentCaseError, match=r"no prompt\.md"):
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


def test_a_legacy_keyword_grader_fails(tmp_path: Path) -> None:
    root = _write_tree(tmp_path, [_row(expected_reason_contains="x")])
    grader = root / "qa" / "verdict-S1" / "graders" / "reason-contains.md"
    grader.write_text('---\ntype: "regex"\n---\n', encoding="utf-8")
    with pytest.raises(AgentCaseError, match="unexpected keyword grader"):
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
    _expect(list_agents(root), ["qa"], "listed agents")


def test_list_agents_of_a_missing_tree_is_empty(tmp_path: Path) -> None:
    _expect(list_agents(tmp_path / "nowhere"), [], "listed agents")
