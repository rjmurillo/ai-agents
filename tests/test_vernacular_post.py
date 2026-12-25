"""Tests for the poster of vernacular review suggestions (issue #8342)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

import pytest

from scripts.ci import vernacular_post as post
from scripts.ci.vernacular_gate import BYPASS_LABEL, Finding
from scripts.ci.vernacular_rules import EXIT_CONFIG, Tell
from scripts.factory.loop_paths import GitResult
from tests.lib.expectations import expect, expect_equal
from tests.skills.review.codeql_repo_fixture import git

if TYPE_CHECKING:
    from scripts.ci.vernacular_gate import Branch, PullRequest


class Review(TypedDict):
    """The review payload the poster sends."""

    commit_id: str
    event: str
    body: str
    comments: list[post.ReviewComment]


OLD = "plain\nold\n"
NEW = "plain\nA pivotal line.\nThe gap is not size,\nit is speed.\n"


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    # The origin also holds pull request 7, which the clone lacks.
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    (origin / "a.md").write_text(OLD, encoding="utf-8")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "base")
    git(tmp_path, "clone", "-q", str(origin), "clone")
    (origin / "a.md").write_text(NEW, encoding="utf-8")
    git(origin, "commit", "-q", "-a", "-m", "change")
    git(origin, "update-ref", "refs/pull/7/head", "HEAD")
    git(origin, "reset", "-q", "--hard", "HEAD~1")
    return tmp_path / "clone"


class GitHub:
    """Stands in for the GitHub calls the poster makes. Git runs for real."""

    def __init__(self, sha: str) -> None:
        head: Branch = {"ref": "feat/x y", "sha": sha, "repo": {"full_name": "fork/r"}}
        self.sha = sha
        self.pull: PullRequest = {
            "number": 7,
            "body": "",
            "base": {"ref": "main", "sha": "", "repo": None},
            "head": head,
            "user": {"login": "someone", "type": "User"},
            "labels": [],
        }
        self.pulls = [self.pull]
        self.comments: list[post.PostedComment] = []
        self.reviews: list[Review] = []
        self.urls: list[str] = []
        self.answer = GitResult(0, "", "")

    def get(self, endpoint: str) -> list[PullRequest] | list[post.PostedComment]:
        self.urls.append(endpoint)
        return self.comments if endpoint.endswith("/comments") else self.pulls

    def send(self, *args: str) -> GitResult:
        if not self.answer.returncode:
            self.reviews.append(json.loads(Path(args[-1]).read_text(encoding="utf-8")))
        return self.answer


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch, clone: Path) -> GitHub:
    fake = GitHub(git(clone.parent / "origin", "rev-parse", "refs/pull/7/head"))
    monkeypatch.setattr(post, "gh_api_paginated", fake.get)
    monkeypatch.setattr(post, "run_gh", fake.send)
    return fake


def _main(clone: Path, github: GitHub) -> int:
    run = {
        "head_branch": "feat/x y",
        "head_sha": github.sha,
        "head_repository": {"full_name": "fork/r", "owner": {"login": "fork"}},
    }
    event = clone.parent / "event.json"
    event.write_text(json.dumps({"workflow_run": run}), encoding="utf-8")
    argv = ["--event", str(event), "--repository", "o/r", "--repo-root", str(clone)]
    return post.main(argv)


def _finding(text: str) -> Finding:
    tell = Tell(1, 3, "banned_word", "pivotal", "a note", 1)
    return Finding("a.md", tell, text, text.replace("pivotal", "important"))


def _comment(login: str, body: str) -> post.PostedComment:
    return {"user": {"login": login, "type": "Bot"}, "body": body}


def test_the_pull_request_is_scanned_again_and_gets_one_review(github: GitHub, clone: Path) -> None:
    expect_equal(_main(clone, github), 0)
    (review,) = github.reviews
    expect_equal((review["commit_id"], review["event"]), (github.sha, "COMMENT"))
    word, contrast = review["comments"]
    expect_equal((word["path"], word["line"], word["side"]), ("a.md", 2, "RIGHT"))
    expect("```suggestion\nAn important line.\n```" in word["body"], word["body"])
    expect_equal(contrast["line"], 3)
    expect("suggestion\n" not in contrast["body"], contrast["body"])
    expect("head=fork%3Afeat%2Fx%20y" in github.urls[0], github.urls[0])


def test_the_working_tree_stays_on_the_default_branch(github: GitHub, clone: Path) -> None:
    main = git(clone, "rev-parse", "origin/main")
    expect_equal(_main(clone, github), 0)
    expect_equal((clone / "a.md").read_text(encoding="utf-8"), OLD)
    expect_equal(git(clone, "rev-parse", "HEAD"), main)


def test_a_second_run_does_not_repeat_a_comment(github: GitHub, clone: Path) -> None:
    _main(clone, github)
    bodies = [comment["body"] for comment in github.reviews[0]["comments"]]
    github.comments = [_comment(post.BOT, body) for body in bodies]
    expect_equal(_main(clone, github), 0)
    expect_equal(len(github.reviews), 1)
    github.comments = [_comment("someone", body) for body in bodies]
    _main(clone, github)
    expect_equal(len(github.reviews), 2)


def test_comments_stop_at_the_limit(
    github: GitHub, clone: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(post, "MAX_COMMENTS", 1)
    expect_equal(_main(clone, github), 0)
    expect_equal(len(github.reviews[0]["comments"]), 1)
    out = capsys.readouterr().out
    expect("1 new comment(s) posted, 1 over the limit" in out, out)


def test_nothing_is_posted_without_a_current_pull_request(github: GitHub, clone: Path) -> None:
    github.pull["head"]["sha"] = "b" * 40
    expect_equal(_main(clone, github), 0)
    github.pulls.clear()
    expect_equal(_main(clone, github), 0)
    expect_equal(github.reviews, [])


def test_nothing_is_posted_under_the_bypass_label(github: GitHub, clone: Path) -> None:
    github.pull["labels"] = [{"name": BYPASS_LABEL}]
    expect_equal(_main(clone, github), 0)
    expect_equal(github.reviews, [])


def test_a_failed_fetch_is_transient(
    github: GitHub, clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    github.pull["number"] = 8
    expect_equal(_main(clone, github), 3)
    expect("could not fetch refs/pull/8/head" in capsys.readouterr().err, "no cause named")


def test_a_missing_base_exits_2(github: GitHub, clone: Path) -> None:
    github.pull["base"]["ref"] = "gone"
    expect_equal(_main(clone, github), 2)


@pytest.mark.parametrize("text", ["not json", "[]", '{"workflow_run": {}}'])
def test_a_bad_event_exits_2(tmp_path: Path, text: str) -> None:
    event = tmp_path / "event.json"
    event.write_text(text, encoding="utf-8")
    expect(post.main(["--event", str(event), "--repository", "o/r"]) == EXIT_CONFIG, "it ran")


def test_a_pull_request_from_a_deleted_fork_is_skipped(github: GitHub, clone: Path) -> None:
    github.pull["head"]["repo"] = None
    expect_equal(_main(clone, github), 0)
    expect_equal(github.reviews, [])


@pytest.mark.parametrize(
    ("error", "code"),
    [
        ("HTTP 422: Unprocessable", 1),
        ("HTTP 502: Bad Gateway", 3),
        ("gh command timed out after 60s", 3),
        ("HTTP 403: Resource not accessible by integration", 4),
    ],
)
def test_a_refused_review_sets_the_exit_code(
    github: GitHub, clone: Path, error: str, code: int
) -> None:
    github.answer = GitResult(1, "", error)
    expect_equal(_main(clone, github), code)


def test_scanned_text_cannot_close_the_suggestion() -> None:
    body = post.build_comment("a.md", 1, [_finding("A pivotal ```` line.")])["body"]
    expect("`````suggestion\nA important ```` line.\n`````" in body, body)
