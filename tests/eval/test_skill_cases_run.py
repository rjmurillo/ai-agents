"""`evals/skills/run.py` builds its scratch root through the skillopt adapter."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace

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


def _dry_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tail: list[str]) -> tuple[int, str]:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    argv = [
        "--out",
        str(tmp_path / "work"),
        "--max-cost-usd",
        "1.00",
        "--judge-model",
        "haiku",
        "--stage",
        "0",
        "--kind",
        "trust",
        "--dry-run",
        *tail,
    ]
    return run.main(argv), ""


def test_host_flags_after_the_separator_reach_the_host_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = _dry_run(tmp_path, monkeypatch, ["--", "--case", "autoplan.R*", "--runs", "1"])
    printed = capsys.readouterr().out
    assert code == run.EXIT_OK
    assert "--case autoplan.R* --runs 1" in printed
    assert "--no-publish" in printed


def test_host_flags_without_the_separator_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(SystemExit) as exc:
        _dry_run(tmp_path, monkeypatch, ["--case", "autoplan.R*", "--runs", "1"])
    assert exc.value.code == 2


def test_a_timeout_logs_the_ceiling_when_the_result_file_cannot_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed set-aside or output write is reported, and the ledger line is still written."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    work = tmp_path / "work"
    # A directory at a target path makes the rename and the write raise a real OSError.
    (work / "result.timeout.json").mkdir(parents=True)
    (work / "result.timeout.json/held").write_text("x", encoding="utf-8")
    (work / "stdout.txt").mkdir()
    real = run.subprocess

    def fake_run(cmd: list[str], **kwargs: bool | float | str) -> None:
        (work / "result.json").write_text('{"costUsd": 0.01, "cases": []}', encoding="utf-8")
        raise real.TimeoutExpired(cmd, float(kwargs["timeout"]))

    fake = SimpleNamespace(
        run=fake_run, TimeoutExpired=real.TimeoutExpired, CompletedProcess=real.CompletedProcess
    )
    monkeypatch.setattr(run, "subprocess", fake)
    monkeypatch.setattr(run, "LEDGER", tmp_path / "ledger.jsonl")
    argv = ["--out", str(work), "--max-cost-usd", "1.00", "--judge-model", "haiku"]
    code = run.main([*argv, "--stage", "0", "--kind", "trust"])
    captured = capsys.readouterr()
    entry = json.loads((tmp_path / "ledger.jsonl").read_text(encoding="utf-8"))
    if code != run.EXIT_EXTERNAL or entry["cost_usd"] != pytest.approx(1.0) or not entry["partial"]:
        pytest.fail(f"exit {code}, ledger line {entry}; expected 3 and a partial 1.0 ceiling")
    if "not set aside" not in str(entry["partial_reason"]):
        pytest.fail(
            f"ledger reason {entry['partial_reason']!r} does not record the failed set-aside"
        )
    reported = all(s in captured.err for s in ("cannot set aside", "cannot write"))
    if not reported or "exit=timeout" not in captured.out:
        pytest.fail(f"stderr {captured.err!r}, stdout {captured.out!r}")
