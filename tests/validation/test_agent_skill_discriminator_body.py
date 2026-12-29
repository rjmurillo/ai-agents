"""The discriminator scores the PR body GitHub holds now (issue #7829)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.validation import agent_skill_discriminator_body as body_module
from scripts.validation import check_agent_skill_discriminator as discriminator

REPO = "owner/repo"
TOKEN = "[skill-discriminator: needs its own context]"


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


@pytest.fixture(autouse=True)
def _no_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(body_module, "_RETRY_DELAY_SECONDS", 0.0)


@pytest.mark.parametrize("live", ["new text\n", ""], ids=["edited", "emptied"])
def test_it_returns_the_body_github_holds(monkeypatch: pytest.MonkeyPatch, live: str) -> None:
    fake = _install(monkeypatch, _completed(0, stdout=live))

    assert body_module.current_pr_body(REPO, "12") == live
    # The filter matters: an unfiltered reply would also score the PR title.
    target = "repos/owner/repo/pulls/12"
    assert fake.commands == [["gh", "api", target, "--jq", '.body // ""']]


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
def test_a_read_that_keeps_failing_raises_after_three_attempts(
    monkeypatch: pytest.MonkeyPatch,
    outcome: subprocess.CompletedProcess[str] | Exception,
    detail: str,
) -> None:
    fake = _install(monkeypatch, outcome)

    with pytest.raises(body_module.BodyReadError, match=detail):
        body_module.current_pr_body(REPO, "12")
    assert len(fake.commands) == 3


def test_a_transient_failure_is_retried_and_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    outcomes = iter([_completed(1, stderr="HTTP 502"), _completed(0, stdout="text")])
    monkeypatch.setattr(body_module.subprocess, "run", lambda *_, **__: next(outcomes))

    assert body_module.current_pr_body(REPO, "12") == "text"
    assert "Body read 1 of 3 failed, owner/repo PR 12: HTTP 502" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("repository", "number"), [("", "12"), (REPO, ""), (REPO, "12/files"), ("../x/y", "12")]
)
def test_a_malformed_target_never_reaches_gh(
    monkeypatch: pytest.MonkeyPatch, repository: str, number: str
) -> None:
    fake = _install(monkeypatch, _completed(0, stdout="unused"))

    with pytest.raises(body_module.BodyReadError, match="not a pull request"):
        body_module.current_pr_body(repository, number)
    assert fake.commands == []


def _candidate_repo(tmp_path: Path) -> Path:
    """Write one agent that scores 2, so only an override token clears it."""
    agent = tmp_path / ".claude" / "agents" / "widget.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: widget\n---\n" + "| a | b |\n" * 10, encoding="utf-8")
    skill = tmp_path / ".claude" / "skills" / "flow" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text('Task(subagent_type="widget")\n', encoding="utf-8")
    return tmp_path


def _run(repo: Path, stale_body: str, number: str) -> int:
    return discriminator.main(
        ["--repo-root", str(repo), "--pr-body", stale_body, "--pr-number", number]
        + ["--changed-files", ".claude/agents/widget.md"]
    )


@pytest.mark.parametrize(
    ("live", "expected"),
    [(TOKEN, 0), ("no token", 1)],
    ids=["token-added-later", "token-removed-later"],
)
def test_an_older_run_scores_the_current_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, live: str, expected: int
) -> None:
    """Overlapping runs reach the same result, whichever one finishes last."""
    _install(monkeypatch, _completed(0, stdout=live))
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    stale = "no token" if expected == 0 else TOKEN

    assert _run(_candidate_repo(tmp_path), stale, "12") == expected


def test_an_ambient_pr_number_does_not_reach_github(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Other jobs export ``PR_NUMBER``; only the flag selects the live body."""
    fake = _install(monkeypatch, _completed(0, stdout="unused"))
    monkeypatch.setenv("PR_NUMBER", "12")
    monkeypatch.setenv("CHANGED_FILES", ".claude/agents/widget.md")
    repo = str(_candidate_repo(tmp_path))

    assert discriminator.main(["--repo-root", repo, "--pr-body", TOKEN]) == 0
    assert fake.commands == []


def test_a_failed_read_never_passes_on_the_older_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(monkeypatch, _completed(1, stderr="HTTP 502"))
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)

    assert _run(_candidate_repo(tmp_path), TOKEN, "12") == 3
    assert "HTTP 502" in capsys.readouterr().err


def test_a_run_without_a_pr_number_scores_the_given_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _install(monkeypatch, _completed(0, stdout="unused"))

    assert _run(_candidate_repo(tmp_path), TOKEN, "") == 0
    assert fake.commands == []
