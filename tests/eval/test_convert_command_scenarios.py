"""Tests for the command corpus mapping in scripts/eval/convert_skill_scenarios.py.

A command verdict file is named for a behavior, not for a skill, so the
converter resolves its stem through ``COMMAND_CORPUS`` to the skill that owns it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from tests.eval._third_party_gap_test_support import load_script

_REPO = Path(__file__).resolve().parents[2]
conv = load_script("convert_skill_scenarios")

STEM = "build-gate-disposition"
FILE = f"{STEM}-scenarios.json"
VERDICT_ROW = {
    "id": "GD-1", "desc": "d", "input": "ctx", "verdict_options": ["STOP", "GO"],
    "expected_verdict": "STOP", "expected_reason_contains": "gate (red)", "rationale": "r",
}  # fmt: skip
D2_ROW = {
    "id": "S1", "desc": "d", "input": "Do the thing.", "expected_signals": [],
    "expected_gate": "gate-x", "rationale": "r",
}  # fmt: skip


def write_rows(directory: Path, stem: str, rows: list[dict[str, Any]], **extra: Any) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{stem}-scenarios.json"
    path.write_text(json.dumps({"scenarios": rows, **extra}), encoding="utf-8")
    return path


def command_repo(tmp_path: Path, stem: str, rows: list[dict[str, Any]], skills=("build",)) -> Path:
    for skill in ("ship", *skills):
        (tmp_path / "src/claude/skills" / skill).mkdir(parents=True)
    # build_cases refuses a tree with no skill-scenarios file, so one row stands in for that corpus.
    d2 = {"skill_path": ".claude/skills/ship/SKILL.md", "skill_id": "ship", "scenarios": [D2_ROW]}
    d2_dir = tmp_path / "tests/evals/skill-scenarios"
    d2_dir.mkdir(parents=True)
    (d2_dir / "ship.json").write_text(json.dumps(d2), encoding="utf-8")
    write_rows(tmp_path / "tests/evals", stem, rows)
    return tmp_path


def verdict_cases(cases: list[Any]) -> list[Any]:
    return [c for c in cases if c.corpus == "verdict"]


def pattern(grader: str) -> str:
    return yaml.safe_load(grader.split("---\n")[1])["pattern"]


class TestCommandCorpus:
    def test_mapped_stem_converts_into_owner_skill_with_regex_graders(self, tmp_path: Path) -> None:
        cases, failures, census = conv.build_cases(command_repo(tmp_path, STEM, [VERDICT_ROW]))
        assert failures == []
        (case,) = verdict_cases(cases)
        assert case.rel_dir == "build/verdict-GD-1"
        assert census.verdict_in_scope == {FILE: 1}
        label = pattern(case.graders["verdict-label"])
        assert re.search(label, '{"verdict": "STOP"}', re.I)
        assert not re.search(label, '{"verdict": "GO"}', re.I)
        reason = pattern(case.graders["reason-contains"])
        assert re.search(reason, "the gate (red) failed", re.I)
        assert not re.search(reason, "the gate failed", re.I)
        assert case.grader_types["regex"] == 2

    def test_mapped_stem_without_skill_directory_is_a_listed_failure(self, tmp_path: Path) -> None:
        rows = [VERDICT_ROW, {**VERDICT_ROW, "id": "GD-2"}]
        cases, failures, census = conv.build_cases(command_repo(tmp_path, STEM, rows, skills=()))
        assert verdict_cases(cases) == []
        assert [(f.file, f.scenario_id) for f in failures] == [(FILE, "GD-1"), (FILE, "GD-2")]
        assert "'build' is not a skill directory" in failures[0].reason
        assert census.verdict_out_of_scope == {}
        assert "Unconverted scenarios: 2" in conv.reconcile(cases, failures, census)

    def test_unknown_key_in_mapped_file_fails(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, STEM, [{**VERDICT_ROW, "bogus": 1}])
        cases, failures, _ = conv.build_cases(repo)
        assert verdict_cases(cases) == []
        assert len(failures) == 1 and "unknown verdict keys" in failures[0].reason

    def test_unknown_file_key_in_mapped_file_fails(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, STEM, [VERDICT_ROW])
        write_rows(repo / "tests/evals", STEM, [VERDICT_ROW], extra=1)
        _, failures, _ = conv.build_cases(repo)
        assert [f.reason for f in failures] == ["unknown file keys"]

    def test_unmapped_non_skill_stem_stays_out_of_scope_and_listed(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "model-routing", [VERDICT_ROW])
        cases, failures, census = conv.build_cases(repo)
        assert failures == [] and verdict_cases(cases) == []
        assert census.verdict_out_of_scope == {"model-routing-scenarios.json": 1}
        assert "model-routing-scenarios.json (1)" in conv.reconcile(cases, failures, census)

    def test_mapped_file_is_read_from_the_command_archive(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, "model-routing", [])
        write_rows(repo / conv.COMMAND_ARCHIVE_DIR, STEM, [VERDICT_ROW])
        cases, failures, _ = conv.build_cases(repo)
        assert failures == []
        assert [c.rel_dir for c in verdict_cases(cases)] == ["build/verdict-GD-1"]

    def test_id_colliding_with_an_existing_case_directory_fails(self, tmp_path: Path) -> None:
        repo = command_repo(tmp_path, STEM, [VERDICT_ROW])
        write_rows(repo / "tests/evals", "build", [VERDICT_ROW])
        _, failures, _ = conv.build_cases(repo)
        assert [f.reason for f in failures] == [
            "case directory build/verdict-GD-1 is produced twice"
        ]

    def test_every_mapped_skill_exists_in_the_real_repo(self) -> None:
        missing = {
            stem: skill
            for stem, skill in conv.COMMAND_CORPUS.items()
            if not conv._skill_exists(_REPO, skill)
        }
        assert missing == {}
        assert len(conv.COMMAND_CORPUS) == 6
