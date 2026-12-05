"""An agent or trust pass sends only allowlisted host flags, before or after `--`."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest

from tests.test_agent_cases_run import REPO, _argv, _repo, run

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
    (["--model=--allow-tools"], "--model=--allow-tools"),
]
# Arguments before `--` or with no `--`: the runner's `host_args` positional takes the bare
# ones, and the host gets them, so the check reads them too.
BEFORE_SEPARATOR = [
    (("stray", "--", "--runs", "1"), "stray"),
    (("stray",), "stray"),
    (("--allow-tools=Write Edit",), "--allow-tools=Write Edit"),
    (("--scaffold x", "--", "--keep-temp"), "--scaffold x"),
    (("-5",), "-5"),
    (("--allow-tools", "Write"), "--allow-tools"),
    (("--judge-model=--allow-tools=Bash",), "--allow-tools=Bash"),
    (("--max", "1"), "'--max' is not a runner option written in full"),
]
MODES = [["--agent", "qa"], ["--agent", "qa", "--probe"], ["--trust"]]


def _no_runner() -> None:
    pytest.fail("the wrapper loaded the runner for a refused command")


@pytest.mark.parametrize("head", MODES)
@pytest.mark.parametrize("host", ALLOWED)
def test_an_allowed_host_flag_passes_a_dry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
    host: list[str],
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, *head, tail=("--", *host)))
    if code != 0:
        pytest.fail(f"exit {code}, expected 0 for {host}")
    printed = capsys.readouterr().out
    if " ".join(host) not in printed:
        pytest.fail(f"{host} missing from the host command {printed!r}")


def _refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    head: list[str],
    tail: tuple[str, ...],
    *,
    dry: bool,
) -> int:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    argv = _argv(tmp_path, *head, tail=tail)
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
    code = _refused(tmp_path, monkeypatch, head, ("--", *refused[0]), dry=True)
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
    code = _refused(tmp_path, monkeypatch, head, ("--", *refused[0]), dry=False)
    _expect_refusal(code, capsys, tmp_path, refused[1])


def test_runner_options_before_the_separator_are_not_host_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    if run.main(_argv(tmp_path, "--agent", "qa")) != 0:
        pytest.fail("a command with no host flags was refused")


@pytest.mark.parametrize("dry", [True, False])
@pytest.mark.parametrize("head", MODES)
@pytest.mark.parametrize("refused", BEFORE_SEPARATOR)
def test_a_host_argument_before_the_separator_is_a_config_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
    refused: tuple[tuple[str, ...], str],
    *,
    dry: bool,
) -> None:
    code = _refused(tmp_path, monkeypatch, head, refused[0], dry=dry)
    _expect_refusal(code, capsys, tmp_path, refused[1])


def test_the_runner_option_list_matches_the_skills_runner() -> None:
    """A runner option missing here would pass its value to the check as a host argument."""
    source = (REPO / "evals/skills/run.py").read_text(encoding="utf-8")
    names = set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', source))
    listed = set(run.run_args.RUNNER_VALUE_OPTIONS) | set(run.run_args.RUNNER_BARE_OPTIONS)
    if names != listed:
        pytest.fail(f"runner options {sorted(names)} differ from the list {sorted(listed)}")


@pytest.mark.parametrize("head", MODES)
def test_a_bare_token_before_the_runner_options_is_named(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
) -> None:
    """The parser puts the later `--` in its unknown list; the refusal names the token."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    code = run.main([*head, "stray", *_argv(tmp_path, tail=("--", "--runs", "1"))])
    _expect_refusal(code, capsys, tmp_path, "'stray' is not a runner option")


@pytest.mark.parametrize("head", MODES)
def test_the_refusal_names_the_stray_flag_not_an_equal_option_value(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: list[str],
) -> None:
    """`--judge-model haiku --model haiku` names `--model`, not the value both share."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    code = run.main(_argv(tmp_path, *head, tail=("--model", "haiku", "--", "--runs", "1")))
    _expect_refusal(code, capsys, tmp_path, "'--model' is not a runner option")
