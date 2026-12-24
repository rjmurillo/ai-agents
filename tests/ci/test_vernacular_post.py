"""Tests for the poster of vernacular review suggestions (issue #8342)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.ci import vernacular_post as post
from scripts.ci import vernacular_rules as rules
from tests.lib.expectations import expect, expect_equal

SHA = "a" * 40
LINE = "A pivotal line."
PATCH = (
    f"@@ -1,2 +1,3 @@\n plain\n-old\n+{LINE}\n+The gap is not size,\n\\ No newline at end of file"
)


class GitHub:
    """Stands in for the two GitHub calls the poster makes."""

    def __init__(self) -> None:
        self.pulls: list[dict[str, Any]] = [
            {
                "number": 7,
                "labels": [],
                "head": {"sha": SHA, "repo": {"full_name": "fork/r"}},
            }
        ]
        self.comments: list[dict[str, Any]] = []
        self.reviews: list[dict[str, Any]] = []
        self.urls: list[str] = []
        self.result = (0, "")

    def get(self, endpoint: str) -> list[dict[str, Any]]:
        self.urls.append(endpoint)
        if endpoint.endswith("/files"):
            return [{"filename": "a.md", "patch": PATCH}, {"filename": "big.md"}]
        return self.comments if endpoint.endswith("/comments") else self.pulls

    def run(self, _args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        code, error = self.result
        if code < 0:
            raise subprocess.TimeoutExpired("gh", 60)
        if code == 0:
            self.reviews.append(json.loads(kwargs["input"]))
        return subprocess.CompletedProcess([], code, "", error)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> GitHub:
    fake = GitHub()
    monkeypatch.setattr(post, "gh_api_paginated", fake.get)
    monkeypatch.setattr(post.subprocess, "run", fake.run)
    return fake


def _finding(**changes: Any) -> dict[str, Any]:
    found = {
        "path": "a.md",
        "line": 2,
        "column": 3,
        "anchor": 2,
        "kind": "banned_word",
        "match": "pivotal",
        "text": LINE,
        "note": "untrusted note",
        "suggestion": "untrusted suggestion",
    }
    return {**found, **changes}


def _main(tmp_path: Path, *findings: dict[str, Any]) -> int:
    (tmp_path / post.FINDINGS_FILE).write_text(json.dumps({"findings": findings}))
    return _main_only(tmp_path)


def _main_only(tmp_path: Path) -> int:
    run = {
        "head_branch": "feat/x y",
        "head_sha": SHA,
        "head_repository": {"full_name": "fork/r", "owner": {"login": "fork"}},
    }
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"workflow_run": run}))
    argv = ["--event", str(event), "--findings-dir", str(tmp_path), "--repository", "o/r"]
    return post.main(argv)


def test_a_finding_becomes_one_suggestion(github: GitHub, tmp_path: Path) -> None:
    expect_equal(_main(tmp_path, _finding()), 0)
    (review,) = github.reviews
    expect_equal((review["commit_id"], review["event"]), (SHA, "COMMENT"))
    (comment,) = review["comments"]
    expect_equal((comment["path"], comment["line"], comment["side"]), ("a.md", 2, "RIGHT"))
    expect("```suggestion\nAn important line.\n```" in comment["body"], comment["body"])
    expect("untrusted" not in json.dumps(review), "artifact text reached the comment")
    expect("head=fork%3Afeat%2Fx%20y" in github.urls[0], github.urls[0])


def test_a_wrapped_finding_gets_a_comment_with_no_suggestion(
    github: GitHub, tmp_path: Path
) -> None:
    item = _finding(
        line=2, anchor=3, kind="contrast_framing", match="The gap", text="The gap is not size,"
    )
    expect_equal(_main(tmp_path, item), 0)
    body = github.reviews[0]["comments"][0]["body"]
    expect("contrast framing" in body and "suggestion\n" not in body, body)


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "Text the pull request does not hold."},
        {"path": "other.md"},
        {"path": "big.md"},
        {"anchor": 1, "line": 1, "text": "plain"},
        {"kind": "made_up"},
        {"match": "crucial"},
        {"match": ""},
        {"column": 0},
    ],
)
def test_a_finding_the_diff_does_not_show_is_dropped(
    github: GitHub, tmp_path: Path, changes: dict[str, Any]
) -> None:
    expect_equal(_main(tmp_path, _finding(**changes)), 0)
    expect_equal(github.reviews, [])


def test_a_second_run_does_not_repeat_a_comment(github: GitHub, tmp_path: Path) -> None:
    _main(tmp_path, _finding())
    body = github.reviews[0]["comments"][0]["body"]
    github.comments = [{"user": {"login": post.BOT}, "body": body}]
    expect_equal(_main(tmp_path, _finding()), 0)
    expect_equal(len(github.reviews), 1)
    github.comments = [{"user": {"login": "someone"}, "body": body}]
    _main(tmp_path, _finding())
    expect_equal(len(github.reviews), 2)


def test_nothing_is_posted_without_a_current_pull_request(github: GitHub, tmp_path: Path) -> None:
    github.pulls[0]["head"]["sha"] = "b" * 40
    expect_equal(_main(tmp_path, _finding()), 0)
    github.pulls = []
    expect_equal(_main(tmp_path, _finding()), 0)
    expect_equal(github.reviews, [])


def test_nothing_is_posted_under_the_bypass_label(github: GitHub, tmp_path: Path) -> None:
    github.pulls[0]["labels"] = [{"name": post.BYPASS_LABEL}]
    expect_equal(_main(tmp_path, _finding()), 0)
    expect_equal(github.reviews, [])


def test_a_run_with_no_findings_says_so(
    github: GitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(_main_only(tmp_path), 0)
    expect_equal(_main(tmp_path), 0)
    out = capsys.readouterr().out
    expect("no findings file" in out and "no line findings" in out, out)
    expect_equal(github.urls, [])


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
    github: GitHub, tmp_path: Path, result: tuple[int, str], code: int
) -> None:
    github.result = result
    expect_equal(_main(tmp_path, _finding()), code)


@pytest.mark.parametrize("text", ["not json", '{"findings": [{"path": "a.md"}]}', "[]"])
def test_a_bad_findings_file_exits_2(github: GitHub, tmp_path: Path, text: str) -> None:
    (tmp_path / post.FINDINGS_FILE).write_text(text)
    expect_equal(_main_only(tmp_path), 2)
    expect_equal(github.urls, [])


def test_an_oversized_findings_file_exits_2(
    github: GitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(post, "MAX_BYTES", 10)
    expect_equal(_main(tmp_path, _finding()), 2)


def test_scanned_text_cannot_close_the_suggestion(github: GitHub) -> None:
    text = "A pivotal ```` line."
    body = post.build_comment("a.md", 1, [_finding(line=1, anchor=1, text=text)])["body"]
    expect("`````suggestion\nAn important ```` line.\n`````" in body, body)


def test_each_scanner_kind_has_a_note() -> None:
    kinds = {kind for kind, _ in rules._linter._STRUCTURAL_PATTERNS}
    expect_equal(set(post.NOTES), kinds | rules.DASH_KINDS | {rules.WORD_KIND})
