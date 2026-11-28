"""`evals/skills/run.py` builds its scratch root through the skillopt adapter."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("skill_cases_run", REPO / "evals/skills/run.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    manifest = repo / "src/claude/.claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    (repo / "src/claude/skills/shipped").mkdir(parents=True)
    (repo / "src/claude/skills/shipped/SKILL.md").write_text("shipped", encoding="utf-8")
    (repo / ".claude/skills/local").mkdir(parents=True)
    (repo / ".claude/skills/local/SKILL.md").write_text("local", encoding="utf-8")
    for skill, case in (("shipped", "S1"), ("shipped", "S2"), ("local", "S1")):
        case_dir = repo / "evals/skills" / skill / case
        (case_dir / "graders").mkdir(parents=True)
        (case_dir / "prompt.md").write_text("p", encoding="utf-8")
        (case_dir / "graders/g.md").write_text("g", encoding="utf-8")
        (case_dir.parent / "decision.json").write_text("{}", encoding="utf-8")
    (repo / "evals/skills/ledger.jsonl").write_text("{}\n", encoding="utf-8")
    return repo


def test_root_holds_plugin_cases_and_repo_local_skill(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    root = run.build_root(repo, tmp_path / "work")
    assert (root / ".claude-plugin/plugin.json").is_file()
    assert (root / "skills/shipped/SKILL.md").is_file()
    assert (root / "skills/local/SKILL.md").is_file()
    assert (root / "evals/shipped/S1/graders/g.md").is_file()
    assert not (root / "evals/ledger.jsonl").exists()
    assert not (root / "evals/shipped/decision.json").exists()


def test_only_keeps_the_named_cases(tmp_path: Path) -> None:
    root = run.build_root(_repo(tmp_path), tmp_path / "work", only=["shipped/S2"])
    assert (root / "evals/shipped/S2/prompt.md").is_file()
    assert not (root / "evals/shipped/S1").exists()
    assert not (root / "evals/local/S1").exists()


def test_only_naming_no_case_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="names no case"):
        run.build_root(_repo(tmp_path), tmp_path / "work", only=["shipped/S9"])


def test_a_work_dir_inside_the_repo_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    with pytest.raises(ValueError, match="outside the repository"):
        run.build_root(repo, repo / "work")


def test_an_existing_root_is_refused_by_the_skillopt_builder(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    run.build_root(repo, tmp_path / "work")
    with pytest.raises(Exception, match="already exists"):
        run.build_root(repo, tmp_path / "work")
