"""The discriminator scores the PR body GitHub holds now (issue #7829)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.validation import agent_skill_discriminator_body as body_module
from scripts.validation import check_agent_skill_discriminator as discriminator

REPO = "owner/repo"


class _FakeGh:
    """Stand in for ``subprocess.run`` and record each command."""

    def __init__(self, outcome: subprocess.CompletedProcess[str] | Exception) -> None:
        self._outcome = outcome
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        self.commands.append(command)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


def _install(
    monkeypatch: pytest.MonkeyPatch, outcome: subprocess.CompletedProcess[str] | Exception
) -> _FakeGh:
    fake = _FakeGh(outcome)
    monkeypatch.setattr(body_module.subprocess, "run", fake)
    return fake


def _completed(code: int, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, stdout=stdout, stderr=stderr)


@pytest.mark.parametrize("live", ["new text\n", ""], ids=["edited", "emptied"])
def test_the_live_body_replaces_the_event_body(monkeypatch: pytest.MonkeyPatch, live: str) -> None:
    fake = _install(monkeypatch, _completed(0, stdout=live))

    assert body_module.current_pr_body("old text", REPO, "12") == live
    assert fake.commands[0][:3] == ["gh", "api", "repos/owner/repo/pulls/12"]


def test_a_run_without_a_pr_reads_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _install(monkeypatch, _completed(0, stdout="unused"))

    assert body_module.current_pr_body("event text", REPO, "") == "event text"
    assert fake.commands == []


@pytest.mark.parametrize(
    ("outcome", "detail"),
    [
        (_completed(1, stderr="HTTP 502"), "HTTP 502"),
        (_completed(4), "gh exited 4"),
        (FileNotFoundError("gh"), "gh"),
        (subprocess.TimeoutExpired("gh", 30), "timed out"),
    ],
    ids=["http-error", "silent-exit", "no-gh", "timeout"],
)
def test_a_failed_read_warns_and_uses_the_event_body(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outcome: subprocess.CompletedProcess[str] | Exception,
    detail: str,
) -> None:
    _install(monkeypatch, outcome)

    assert body_module.current_pr_body("event text", REPO, "12") == "event text"
    warning = capsys.readouterr().err
    assert "WARNING" in warning
    assert detail in warning


@pytest.mark.parametrize(
    ("repository", "number"), [("", "12"), (REPO, "12/files"), ("../x/y", "12")]
)
def test_a_malformed_target_never_reaches_gh(
    monkeypatch: pytest.MonkeyPatch, repository: str, number: str
) -> None:
    fake = _install(monkeypatch, _completed(0, stdout="unused"))

    assert body_module.current_pr_body("event text", repository, number) == "event text"
    assert fake.commands == []


@pytest.mark.parametrize(
    ("live", "expected"),
    [("[skill-discriminator: needs its own context]", 0), ("no token", 1)],
    ids=["token-added-later", "token-removed-later"],
)
def test_an_older_run_scores_the_current_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, live: str, expected: int
) -> None:
    """Both overlapping runs reach the same result, whichever one finishes last."""
    agent = tmp_path / ".claude" / "agents" / "widget.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: widget\n---\n" + "| a | b |\n" * 10, encoding="utf-8")
    skill = tmp_path / ".claude" / "skills" / "flow" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text('Task(subagent_type="widget")\n', encoding="utf-8")
    _install(monkeypatch, _completed(0, stdout=live))
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    stale = "no token" if expected == 0 else "[skill-discriminator: old reason]"

    code = discriminator.main(
        ["--repo-root", str(tmp_path), "--pr-body", stale, "--pr-number", "12"]
        + ["--changed-files", ".claude/agents/widget.md"]
    )

    assert code == expected
