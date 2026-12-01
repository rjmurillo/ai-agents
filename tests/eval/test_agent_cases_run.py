"""`evals/agents/run.py` builds one scratch root per agent and selects the agent by settings."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("agent_cases_run", REPO / "evals/agents/run.py")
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
    for agent in ("qa", "critic", "orphan"):
        (repo / f"src/claude/agents/{agent}.md").parent.mkdir(parents=True, exist_ok=True)
        (repo / f"src/claude/agents/{agent}.md").write_text("agent", encoding="utf-8")
    for agent, case in (("qa", "verdict-S1"), ("qa", "verdict-S2"), ("critic", "verdict-S1")):
        case_dir = repo / "evals/agents" / agent / case
        (case_dir / "graders").mkdir(parents=True)
        (case_dir / "prompt.md").write_text("p", encoding="utf-8")
        (case_dir / "graders/g.md").write_text("g", encoding="utf-8")
    trust = repo / "evals/agents/_trust"
    (trust / "cases/oracle").mkdir(parents=True)
    (trust / "cases/oracle/prompt.md").write_text("p", encoding="utf-8")
    (trust / "agents").mkdir()
    (trust / "agents/zz-probe.md").write_text("probe", encoding="utf-8")
    return repo


def _settings(root: Path) -> dict[str, str]:
    return json.loads((root / "settings.json").read_text(encoding="utf-8"))


def test_root_selects_the_agent_and_stages_only_its_cases(tmp_path: Path) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa")
    assert _settings(root) == {"agent": "qa"}
    assert (root / "evals/qa/verdict-S1/graders/g.md").is_file()
    assert (root / "evals/qa/verdict-S2/prompt.md").is_file()
    assert not (root / "evals/critic").exists()
    assert not (root / "evals/_trust").exists()


def test_only_keeps_the_named_cases(tmp_path: Path) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa", only=["qa/verdict-S2"])
    assert (root / "evals/qa/verdict-S2/prompt.md").is_file()
    assert not (root / "evals/qa/verdict-S1").exists()


def test_only_naming_no_case_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="names no case"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa", only=["qa/verdict-S9"])


def test_unknown_agent_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no agent file"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", "nope")


def test_agent_without_case_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no case directory"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", "orphan")


def test_a_work_dir_inside_the_repo_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    with pytest.raises(ValueError, match="outside the repository"):
        run.build_agent_root(repo, repo / "work", "qa")


def test_an_existing_plugin_settings_file_keeps_its_other_keys(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "src/claude/settings.json").write_text('{"keep": 1, "agent": "old"}', encoding="utf-8")
    root = run.build_agent_root(repo, tmp_path / "work", "critic")
    assert json.loads((root / "settings.json").read_text(encoding="utf-8")) == {
        "keep": 1,
        "agent": "critic",
    }


def test_trust_root_copies_the_probe_agent_and_selects_it(tmp_path: Path) -> None:
    root = run.build_trust_root(_repo(tmp_path), tmp_path / "work")
    assert _settings(root) == {"agent": "zz-probe"}
    assert (root / "agents/zz-probe.md").read_text(encoding="utf-8") == "probe"
    assert (root / "evals/oracle/prompt.md").is_file()


def _argv(tmp_path: Path, *head: str, tail: tuple[str, ...] = ()) -> list[str]:
    return [
        *head,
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


def test_dry_run_prints_the_guarded_command_and_writes_no_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(run, "LEDGER", ledger)
    code = run.main(_argv(tmp_path, "--agent", "qa", tail=("--", "--runs", "1")))
    printed = capsys.readouterr().out
    assert code == 0
    assert "--no-publish" in printed and "--trust-plugin" in printed
    assert "--runs 1" in printed
    assert not ledger.exists()
    assert _settings(tmp_path / "work/root") == {"agent": "qa"}


def test_a_second_run_on_the_same_out_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    assert run.main(_argv(tmp_path, "--agent", "qa")) == 0
    assert run.main(_argv(tmp_path, "--agent", "qa")) == run.EXIT_CONFIG
    assert "pass a new --out" in capsys.readouterr().err


def test_a_pass_appends_one_labeled_line_to_the_agent_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not a dry run: the host call is replaced, so the ledger write is the thing under test."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(run, "LEDGER", ledger)
    real_run = subprocess.run
    host_calls: list[list[str]] = []

    def fake_run(cmd: Any, **kwargs: Any) -> Any:
        if list(cmd[:3]) != ["claude", "plugin", "eval"]:
            return real_run(cmd, **kwargs)
        host_calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    argv = [a for a in _argv(tmp_path, "--agent", "qa") if a != "--dry-run"]
    assert run.main(argv) == 0
    assert len(host_calls) == 1 and "--no-publish" in host_calls[0]
    lines = ledger.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["skill"] == "agent:qa"
    # The fake host writes no result JSON, so the wrapper logs the ceiling as the cost.
    assert entry["cost_usd"] == 1.0
    assert entry["cumulative_usd"] == 1.0


def test_trust_dry_run_selects_the_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    assert run.main(_argv(tmp_path, "--trust")) == 0
    assert "--no-publish" in capsys.readouterr().out
    assert _settings(tmp_path / "work/root") == {"agent": "zz-probe"}


@pytest.mark.parametrize("head", [["--agent", "qa", "--trust"], []])
def test_agent_and_trust_together_or_neither_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: list[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    assert run.main(_argv(tmp_path, *head)) == run.EXIT_CONFIG


def test_unknown_agent_through_the_cli_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    assert run.main(_argv(tmp_path, "--agent", "nope")) == run.EXIT_CONFIG


def test_trust_cases_on_disk_are_well_formed() -> None:
    trust = REPO / "evals/agents/_trust"
    probe = (trust / "agents/zz-probe.md").read_text(encoding="utf-8")
    assert "name: zz-probe" in probe and "description: " in probe
    assert "PROBE-7Q4-ZEBRA" in probe
    for case, match in (("oracle", "contains"), ("known-bad", "not_contains")):
        head = (trust / "cases" / case / "prompt.md").read_text(encoding="utf-8").split("---")[1]
        assert yaml.safe_load(head)["model"] == "haiku"
        (grader,) = (trust / "cases" / case / "graders").glob("*.md")
        spec = yaml.safe_load(grader.read_text(encoding="utf-8").split("---")[1])
        assert spec["pattern"] == "PROBE-7Q4-ZEBRA"
        assert spec["match"] == match and spec["arm"] == "both"
        assert spec["target"] == "last_message"
