"""The discriminator scores the PR body GitHub holds now (issue #7829)."""

from __future__ import annotations

import itertools
from typing import TYPE_CHECKING
from unittest.mock import Mock, call

import pytest

from scripts.validation import agent_skill_discriminator_body as body_module
from scripts.validation import check_agent_skill_discriminator as discriminator
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

REPO = "owner/repo"
ENDPOINT = "repos/owner/repo/pulls/12"
OVERRIDE = "[skill-discriminator: needs its own context]"
Reply = tuple[dict[str, str | None] | list[str] | None, str]

BAD_GATEWAY: Reply = (None, "gh: Bad Gateway (HTTP 502)")
# ADR-035: an external source did not answer.
EXTERNAL_ERROR = 3


def _install(monkeypatch: pytest.MonkeyPatch, *replies: Reply) -> Mock:
    # Each call takes the next reply, and the last one repeats.
    endless = itertools.chain(replies, itertools.repeat(replies[-1]))
    fake = Mock(side_effect=endless)
    monkeypatch.setattr(body_module, "gh_api_get", fake)
    monkeypatch.setattr(body_module, "_RETRY_DELAY_SECONDS", 0.0)
    return fake


def _holds(body: str | None) -> Reply:
    return {"title": f"title {OVERRIDE}", "body": body}, ""


@pytest.mark.parametrize(
    ("live", "expected"),
    [("new text\n", "new text\n"), ("", ""), (None, "")],
    ids=["edited", "emptied", "never-written"],
)
def test_it_returns_the_body_github_holds(
    monkeypatch: pytest.MonkeyPatch, live: str | None, expected: str
) -> None:
    fake = _install(monkeypatch, _holds(live))

    expect_equal(body_module.current_pr_body(REPO, "12"), expected)
    fake.assert_called_once_with(ENDPOINT)


@pytest.mark.parametrize(
    ("reply", "detail"),
    [
        (BAD_GATEWAY, "HTTP 502"),
        (({"message": "odd"}, ""), "no pull request body"),
        (([], ""), "no pull request body"),
    ],
    ids=["http-error", "no-body-field", "not-an-object"],
)
def test_a_read_that_keeps_failing_raises_after_three_attempts(
    monkeypatch: pytest.MonkeyPatch, reply: Reply, detail: str
) -> None:
    fake = _install(monkeypatch, reply)

    with pytest.raises(body_module.BodyReadError, match=detail):
        body_module.current_pr_body(REPO, "12")
    expect_equal(fake.call_args_list, [call(ENDPOINT)] * 3)


def test_a_transient_failure_is_retried_and_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(monkeypatch, BAD_GATEWAY, _holds("text"))

    expect_equal(body_module.current_pr_body(REPO, "12"), "text")
    logged = capsys.readouterr().err
    expect("Body read 1 of 3 failed, owner/repo PR 12: gh: Bad Gateway" in logged, logged)


@pytest.mark.parametrize(
    ("repository", "number"), [("", "12"), (REPO, ""), (REPO, "12/files"), ("../x/y", "12")]
)
def test_a_malformed_target_never_reaches_github(
    monkeypatch: pytest.MonkeyPatch, repository: str, number: str
) -> None:
    fake = _install(monkeypatch, _holds("unused"))

    with pytest.raises(body_module.BodyReadError, match="not a pull request"):
        body_module.current_pr_body(repository, number)
    fake.assert_not_called()


@pytest.fixture
def candidate_repo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    # One agent that scores 2, so only an override token clears it.
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    agent = tmp_path / ".claude" / "agents" / "widget.md"
    agent.parent.mkdir(parents=True)
    agent.write_text("---\nname: widget\n---\n" + "| a | b |\n" * 10, encoding="utf-8")
    skill = tmp_path / ".claude" / "skills" / "flow" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text('Task(subagent_type="widget")\n', encoding="utf-8")
    return tmp_path


def _run(repo: Path, stale_body: str, *extra: str) -> int:
    command = ["--repo-root", str(repo), "--pr-body", stale_body]
    return discriminator.main([*command, "--changed-files", ".claude/agents/widget.md", *extra])


@pytest.mark.parametrize(
    ("stale", "live", "expected"),
    [("no token", OVERRIDE, 0), (OVERRIDE, "no token", 1)],
    ids=["token-added-later", "token-removed-later"],
)
def test_an_older_run_scores_the_current_body(
    monkeypatch: pytest.MonkeyPatch, candidate_repo: Path, stale: str, live: str, expected: int
) -> None:
    """Overlapping runs reach the same result, whichever one finishes last."""
    _install(monkeypatch, _holds(live))

    expect_equal(_run(candidate_repo, stale, "--pr-number", "12"), expected)


def test_a_failed_read_never_passes_on_the_older_body(
    monkeypatch: pytest.MonkeyPatch, candidate_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _install(monkeypatch, BAD_GATEWAY)

    expect_equal(_run(candidate_repo, OVERRIDE, "--pr-number", "12"), EXTERNAL_ERROR)
    logged = capsys.readouterr().err
    expect(
        "Could not read the current PR body, owner/repo PR 12: gh: Bad Gateway" in logged, logged
    )


@pytest.mark.parametrize("extra", [(), ("--pr-number", "")], ids=["no-flag", "empty-flag"])
def test_without_the_flag_it_scores_the_given_body(
    monkeypatch: pytest.MonkeyPatch, candidate_repo: Path, extra: tuple[str, ...]
) -> None:
    """Other jobs export ``PR_NUMBER``; only the flag selects the live body."""
    fake = _install(monkeypatch, _holds("unused"))
    monkeypatch.setenv("PR_NUMBER", "12")

    expect_equal(_run(candidate_repo, OVERRIDE, *extra), 0)
    fake.assert_not_called()
