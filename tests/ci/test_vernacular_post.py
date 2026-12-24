"""Tests for the poster of vernacular review suggestions (issue #8342)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.ci import vernacular_post as post
from scripts.ci.vernacular_gate import BYPASS_LABEL, Finding
from tests.lib.expectations import expect, expect_equal
from tests.skills.review.codeql_repo_fixture import git

REAL_RUN = subprocess.run
OLD = "plain\nold\n"
NEW = "plain\nA pivotal line.\nThe gap is not size,\nit is speed.\n"


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    """A clone of main. Its origin also holds pull request 7, which the clone lacks."""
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
        self.sha = sha
        self.pulls: list[dict[str, Any]] = [
            {
                "number": 7,
                "labels": [],
                "base": {"ref": "main"},
                "head": {"sha": sha, "repo": {"full_name": "fork/r"}},
            }
        ]
        self.comments: list[dict[str, Any]] = []
        self.reviews: list[dict[str, Any]] = []
        self.urls: list[str] = []
        self.result = (0, "")

    def get(self, endpoint: str) -> list[dict[str, Any]]:
        self.urls.append(endpoint)
        return self.comments if endpoint.endswith("/comments") else self.pulls

    def run(self, args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if args[0] == "git":
            return REAL_RUN(args, **kwargs)
        code, error = self.result
        if code < 0:
            raise subprocess.TimeoutExpired("gh", 60)
        if code == 0:
            self.reviews.append(json.loads(kwargs["input"]))
        return subprocess.CompletedProcess([], code, "", error)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch, clone: Path) -> GitHub:
    fake = GitHub(git(clone.parent / "origin", "rev-parse", "refs/pull/7/head"))
    monkeypatch.setattr(post, "gh_api_paginated", fake.get)
    monkeypatch.setattr(subprocess, "run", fake.run)
    return fake


def _main(clone: Path, github: GitHub, **changes: Any) -> int:
    run = {
        "head_branch": "feat/x y",
        "head_sha": github.sha,
        "head_repository": {"full_name": "fork/r", "owner": {"login": "fork"}},
        **changes,
    }
    event = clone.parent / "event.json"
    event.write_text(json.dumps({"workflow_run": run}), encoding="utf-8")
    argv = ["--event", str(event), "--repository", "o/r", "--repo-root", str(clone)]
    return post.main(argv)


def _finding(text: str) -> Finding:
    note, suggestion = "a note", text.replace("pivotal", "important")
    return Finding("a.md", 1, 3, "banned_word", "pivotal", note, 1, text, suggestion)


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
    github.comments = [{"user": {"login": post.BOT}, "body": body} for body in bodies]
    expect_equal(_main(clone, github), 0)
    expect_equal(len(github.reviews), 1)
    github.comments = [{"user": {"login": "someone"}, "body": body} for body in bodies]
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
    github.pulls[0]["head"]["sha"] = "b" * 40
    expect_equal(_main(clone, github), 0)
    github.pulls = []
    expect_equal(_main(clone, github), 0)
    expect_equal(github.reviews, [])


def test_nothing_is_posted_under_the_bypass_label(github: GitHub, clone: Path) -> None:
    github.pulls[0]["labels"] = [{"name": BYPASS_LABEL}]
    expect_equal(_main(clone, github), 0)
    expect_equal(github.reviews, [])


def test_a_failed_fetch_is_transient(
    github: GitHub, clone: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    github.pulls[0]["number"] = 8
    expect_equal(_main(clone, github), 3)
    expect("could not fetch refs/pull/8/head" in capsys.readouterr().err, "no cause named")


def test_a_missing_base_exits_2(github: GitHub, clone: Path) -> None:
    github.pulls[0]["base"]["ref"] = "gone"
    expect_equal(_main(clone, github), 2)


@pytest.mark.parametrize("text", ["not json", "[]", '{"workflow_run": {}}'])
def test_a_bad_event_exits_2(tmp_path: Path, text: str) -> None:
    event = tmp_path / "event.json"
    event.write_text(text, encoding="utf-8")
    expect(post.main(["--event", str(event), "--repository", "o/r"]) == 2, "not 2")


@pytest.mark.parametrize(
    ("result", "code"),
    [
        ((1, "HTTP 422: Unprocessable"), 1),
        ((1, "HTTP 502: Bad Gateway"), 3),
        ((-1, ""), 3),
        ((1, "HTTP 403: Resource not accessible by integration"), 4),
    ],
)
def test_a_refused_review_sets_the_exit_code(
    github: GitHub, clone: Path, result: tuple[int, str], code: int
) -> None:
    github.result = result
    expect_equal(_main(clone, github), code)


def test_scanned_text_cannot_close_the_suggestion() -> None:
    body = post.build_comment("a.md", 1, [_finding("A pivotal ```` line.")])["body"]
    expect("`````suggestion\nA important ```` line.\n`````" in body, body)
