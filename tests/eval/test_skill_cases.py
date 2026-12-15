"""Tests for scripts/eval/skill_cases.py, the reader of the converted case tree."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.eval import _skill_case_tree_test_support as support

sc = support.sc


def _case(root: Path, skill: str, cid: str, tags: list[str], body: str = "do it\n", **extra: str):
    case = root / skill / cid
    (case / "graders").mkdir(parents=True)
    meta = {"name": f"{skill}.{cid}", "description": "d", "expected_outcome": "o", "tags": tags}
    meta.update(extra)
    front = "\n".join(f"{k}: {json.dumps(v)}" for k, v in meta.items())
    (case / "prompt.md").write_text(f"---\n{front}\n---\n{body}", encoding="utf-8")
    return case


def test_parse_frontmatter_reads_json_values() -> None:
    meta, body = sc.parse_frontmatter('---\nname: "a"\ntags: ["x"]\n---\nbody\n', "w")
    assert meta == {"name": "a", "tags": ["x"]}
    assert body == "body\n"


@pytest.mark.parametrize(
    "text", ["no front", '---\nname: "a"\n', "---\nbad line\n---\n", "---\nname: nojson\n---\n"]
)
def test_parse_frontmatter_rejects_malformed(text: str) -> None:
    with pytest.raises(sc.CaseTreeError):
        sc.parse_frontmatter(text, "w")


def test_case_reads_route_order_gate_family_from_tags(tmp_path: Path) -> None:
    tags = ["route:spec", "forbid-route:plan", "order:1:b", "order:0:a", "gate:go", "family:f"]
    _case(tmp_path, "s", "S1", tags)
    case = sc.load_cases("s", tmp_path)[0]
    assert (case.routes, case.forbidden_routes) == (["spec"], ["plan"])
    assert case.order == ["a", "b"]
    assert (case.gate, case.family) == ("go", "f")


def test_case_without_optional_tags_has_empty_values(tmp_path: Path) -> None:
    _case(tmp_path, "s", "S1", [])
    case = sc.load_cases("s", tmp_path)[0]
    assert case.gate is None and case.family is None and case.order == []
    assert case.signals == [] and case.grader_names == []


def test_natural_order_reads_s2_before_s10(tmp_path: Path) -> None:
    for cid in ("S10", "S2", "S1"):
        _case(tmp_path, "s", cid, [])
    assert [c.case_id for c in sc.load_cases("s", tmp_path)] == ["S1", "S2", "S10"]


def test_verdict_filter_splits_the_two_corpora(tmp_path: Path) -> None:
    _case(tmp_path, "s", "S1", [])
    _case(tmp_path, "s", "verdict-S1", ["corpus:verdict"])
    assert [c.case_id for c in sc.load_cases("s", tmp_path, verdict=False)] == ["S1"]
    assert [c.case_id for c in sc.load_cases("s", tmp_path, verdict=True)] == ["verdict-S1"]
    assert len(sc.load_cases("s", tmp_path)) == 2


def test_report_cases_are_in_neither_filtered_corpus(tmp_path: Path) -> None:
    _case(tmp_path, "s", "S1", [])
    _case(tmp_path, "s", "verdict-S1", ["corpus:verdict"])
    _case(tmp_path, "s", "report-S1", ["corpus:report"])
    assert [c.case_id for c in sc.load_cases("s", tmp_path, verdict=False)] == ["S1"]
    assert [c.case_id for c in sc.load_cases("s", tmp_path, verdict=True)] == ["verdict-S1"]
    assert len(sc.load_cases("s", tmp_path)) == 3


def test_sidecars_load_when_present(tmp_path: Path) -> None:
    case = _case(tmp_path, "s", "S1", [])
    (case / "decision.json").write_text('{"k": 1}', encoding="utf-8")
    (case / "proof-points.json").write_text('[{"desc": "d"}]', encoding="utf-8")
    loaded = sc.load_cases("s", tmp_path)[0]
    assert loaded.decision == {"k": 1} and loaded.proof_points == [{"desc": "d"}]


def test_signals_come_from_the_judge_criteria(tmp_path: Path) -> None:
    case = _case(tmp_path, "s", "S1", [])
    (case / "graders" / "judge.md").write_text(
        f'---\ntype: "llm"\n---\n{sc.SIGNALS_PREFIX}a; b.\n', encoding="utf-8"
    )
    loaded = sc.load_cases("s", tmp_path)[0]
    assert loaded.signals == ["a", "b"] and loaded.grader_names == ["judge"]


def test_skill_names_skip_underscore_dirs_and_files(tmp_path: Path) -> None:
    _case(tmp_path, "real", "S1", [])
    (tmp_path / "_trust").mkdir()
    (tmp_path / "run.py").write_text("", encoding="utf-8")
    assert sc.skill_names(tmp_path) == ["real"]
    assert sc.skill_names(tmp_path / "missing") == []


def test_missing_skill_or_underscore_skill_has_no_cases(tmp_path: Path) -> None:
    assert sc.case_dirs("nope", tmp_path) == []
    _case(tmp_path, "_trust", "S1", [])
    assert sc.case_dirs("_trust", tmp_path) == []


def test_case_by_id_finds_one_and_rejects_unknown(tmp_path: Path) -> None:
    _case(tmp_path, "s", "S1", [])
    assert sc.case_by_id("s", "S1", tmp_path).name == "s.S1"
    with pytest.raises(sc.CaseTreeError):
        sc.case_by_id("s", "S9", tmp_path)


def test_route_fields_works_on_text() -> None:
    prompt = '---\ntags: ["route:a", "gate:g"]\n---\nhello\n'
    out = sc.route_fields(prompt, f"{sc.SIGNALS_PREFIX}x.\n", "w")
    assert out == {
        "input": "hello",
        "expected_route": ["a"],
        "forbidden_routes": [],
        "expected_gate": "g",
        "expected_signals": ["x"],
    }


def test_route_fields_rejects_non_list_tags() -> None:
    with pytest.raises(sc.CaseTreeError):
        sc.route_fields('---\ntags: "x"\n---\nb\n', None, "w")


def test_real_tree_loads_every_skill() -> None:
    names = sc.skill_names()
    assert names and "autoplan" in names
    assert all(sc.load_cases(n) for n in names)
