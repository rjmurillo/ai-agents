"""An agent or trust pass sends only allowlisted host flags after `--`."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.test_agent_cases_run import _argv, _repo, run

if TYPE_CHECKING:
    from pathlib import Path

ALLOWED = [
    ["--runs", "2"],
    ["--runs=2"],
    ["--ablation", "no-skill"],
    ["--case", "verdict-S1", "--case", "verdict-S2"],
    ["--case=verdict-S1"],
    ["--model", "haiku"],
    ["--model=haiku"],
    ["--concurrency", "2"],
    ["--concurrency=2"],
    ["-j", "2"],
    ["--keep-temp"],
    ["--runs", "1", "--model", "haiku", "--keep-temp", "-j", "4"],
]
REFUSED = [
    (["--allow-tools", "Write"], "--allow-tools"),
    (["--allow-tools=Write"], "--allow-tools=Write"),
    (["--scaffold"], "--scaffold"),
    (["--dangerously-skip-permissions"], "--dangerously-skip-permissions"),
    (["stray"], "stray"),
    (["--runs", "1", "stray"], "stray"),
    (["--keep-temp=1"], "--keep-temp=1"),
    (["--runs"], "--runs"),
    (["--runs", "--scaffold"], "--runs"),
    (["-j"], "-j"),
    (["--", "--scaffold"], "'--'"),
]
MODES = [["--agent", "qa"], ["--agent", "qa", "--probe"], ["--trust"]]


def _no_runner() -> None:
    pytest.fail("the wrapper loaded the runner for a refused command")


@pytest.mark.parametrize("head", MODES)
@pytest.mark.parametrize("host", ALLOWED)
def test_an_allowed_host_flag_passes_a_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: list[str], host: list[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, *head, tail=("--", *host)))
    if code != 0:
        pytest.fail(f"exit {code}, expected 0 for {host}")


def _refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    head: list[str],
    host: list[str],
    *,
    dry: bool,
) -> int:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    argv = _argv(tmp_path, *head, tail=("--", *host))
    if not dry:
        argv.remove("--dry-run")
    return int(run.main(argv))


def _expect_refusal(
    code: int, capsys: pytest.CaptureFixture[str], tmp_path: Path, needle: str
) -> None:
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or not err.startswith("config error: ") or needle not in err:
        pytest.fail(f"exit {code}, stderr {err!r}, expected a refusal naming {needle}")
    if (tmp_path / "work/root").exists():
        pytest.fail("the wrapper built a root for a refused host flag")


@pytest.mark.parametrize("head", MODES)
@pytest.mark.parametrize("refused", REFUSED)
def test_a_refused_host_flag_is_a_config_error_on_a_dry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
    refused: tuple[list[str], str],
) -> None:
    code = _refused(tmp_path, monkeypatch, head, refused[0], dry=True)
    _expect_refusal(code, capsys, tmp_path, refused[1])


@pytest.mark.parametrize("head", MODES)
@pytest.mark.parametrize("refused", REFUSED)
def test_a_refused_host_flag_is_a_config_error_on_a_paid_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
    refused: tuple[list[str], str],
) -> None:
    code = _refused(tmp_path, monkeypatch, head, refused[0], dry=False)
    _expect_refusal(code, capsys, tmp_path, refused[1])


def test_runner_options_before_the_separator_are_not_host_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    if run.main(_argv(tmp_path, "--agent", "qa")) != 0:
        pytest.fail("a command with no host flags was refused")
