"""`--probe` stages the agent root without the `agent` key, so a pass measures selection."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.test_agent_cases_run import _argv, _load, _repo, _settings, run

if TYPE_CHECKING:
    from pathlib import Path


def test_a_probe_root_keeps_the_cases_and_the_agent_file_but_selects_nothing(
    tmp_path: Path,
) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa", probe=True)
    if "agent" in _settings(root):
        pytest.fail(f"probe settings {_settings(root)} still select an agent")
    if not (root / "evals/qa/verdict-S1/graders/g.md").is_file():
        pytest.fail("qa/verdict-S1 grader was not staged")
    if not (root / "evals/qa/verdict-S2/prompt.md").is_file():
        pytest.fail("qa/verdict-S2 prompt was not staged")
    if (root / "evals/critic").exists():
        pytest.fail("critic cases were staged for the qa probe root")
    if (root / "agents/qa.md").read_text(encoding="utf-8") != "agent":
        pytest.fail("the qa agent file is not under the staged plugin agents/")


def test_the_plain_agent_root_still_selects_the_agent(tmp_path: Path) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa")
    if _settings(root) != {"agent": "qa"}:
        pytest.fail(f"settings {_settings(root)}, expected agent qa")


def test_a_probe_root_drops_only_the_agent_key_of_an_existing_settings_file(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    (repo / "src/claude/settings.json").write_text('{"keep": 1, "agent": "old"}', encoding="utf-8")
    root = run.build_agent_root(repo, tmp_path / "work", "critic", probe=True)
    written = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    if written != {"keep": 1}:
        pytest.fail(f"settings {written}, expected only keep=1")


def test_a_probe_root_keeps_the_agent_guards(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    with pytest.raises(ValueError, match="no agent file"):
        run.build_agent_root(repo, tmp_path / "work", "nope", probe=True)
    with pytest.raises(ValueError, match="bad agent name"):
        run.build_agent_root(repo, tmp_path / "work2", "../qa", probe=True)


def _no_runner() -> None:
    """Stand-in for `run._skills_run`: a refused command must not load the runner."""
    pytest.fail("the wrapper loaded the runner for a refused command")


@pytest.mark.parametrize("head", [["--probe"], ["--probe", "--trust"]])
def test_probe_without_an_agent_or_with_trust_is_a_config_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    code = run.main(_argv(tmp_path, *head))
    if code != run.EXIT_CONFIG:
        pytest.fail(f"exit {code}, expected {run.EXIT_CONFIG}")
    if not capsys.readouterr().err.startswith("config error: "):
        pytest.fail("the refusal is not a `config error:` line on stderr")
    if (tmp_path / "work/root").exists():
        pytest.fail("the wrapper built a root for a refused command")


def test_a_probe_with_agent_and_trust_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    code = run.main(_argv(tmp_path, "--agent", "qa", "--probe", "--trust"))
    if code != run.EXIT_CONFIG or (tmp_path / "work/root").exists():
        pytest.fail(f"exit {code}, or a root was built")


def test_a_paid_probe_pass_is_refused_when_the_owner_read_guard_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_a, **_k: "owner has not read")
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    argv = [a for a in _argv(tmp_path, "--agent", "qa", "--probe") if a != "--dry-run"]
    code = run.main(argv)
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "a paid pass is refused: owner has not read" not in err:
        pytest.fail(f"exit {code}, stderr {err!r}")
    if (tmp_path / "work/root").exists():
        pytest.fail("the wrapper built a root for a refused paid probe")


def test_a_paid_probe_pass_keeps_temp_and_stages_the_unselected_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_a, **_k: "")
    runner = _load("skills_run_probe", "evals/skills/run.py")
    commands: list[list[str]] = []

    def fake_host(cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        commands.append(cmd)
        (out / "result.json").write_text('{"cases": []}', encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr=""), None

    monkeypatch.setattr(runner, "_run_host", fake_host)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    argv = [a for a in _argv(tmp_path, "--agent", "qa", "--probe") if a != "--dry-run"]
    run.main(argv)
    if len(commands) != 1 or commands[0].count("--keep-temp") != 1:
        pytest.fail(f"expected one --keep-temp in one host command, got {commands}")
    if "agent" in _settings(tmp_path / "work/root"):
        pytest.fail("the probe pass staged a root that selects an agent")
    if not (tmp_path / "work/aggregate-result.json").is_file():
        pytest.fail("the probe pass wrote no aggregate-result.json")
