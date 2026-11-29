"""Tests for scripts/eval/build_review_feedback_corpus.py.

The git seam is a callable over an argv tuple. ``main`` tests replace
``git_run`` with a dispatcher on the git subcommand, so the real admission
steps in ``_third_party_gap_build.admit`` run against canned git output.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.eval._third_party_gap_test_support import load_script

REVIEWED, FIX, BASE, MB = "a" * 40, "f" * 40, "b" * 40, "c" * 40
URL_PREFIX = "https://github.com/o/r/pull/1#discussion_r"
BOT = "coderabbitai[bot]"


@pytest.fixture
def mod() -> Any:
    return load_script("build_review_feedback_corpus")


def comment(login: str, body: str = "x", n: int = 1, commit: str = REVIEWED) -> dict[str, Any]:
    return {
        "author": {"login": login},
        "body": body,
        "originalCommit": {"oid": commit},
        "url": f"{URL_PREFIX}{n}",
    }


def thread(*comments: dict[str, Any], path: str = "a.py", line: int = 4) -> dict[str, Any]:
    return {"path": path, "originalLine": line, "isResolved": True, "comments": list(comments)}


def pull(number: int, author: str, *threads: dict[str, Any]) -> dict[str, Any]:
    return {
        "number": number,
        "baseRefOid": BASE,
        "author": {"login": author},
        "title": f"pr {number}",
        "reviewThreads": list(threads),
    }


def accepted_thread(n: int = 1, opener: str = BOT) -> dict[str, Any]:
    return thread(comment(opener, "finding", n), comment("alice", "Fixed in abcdef1."))


def row(pr: int, rid: str | None, disposition: str = "accepted") -> dict[str, Any]:
    return {"pr": pr, "id": rid, "disposition": disposition, "first_reply": "Fixed in abcdef1."}


def admitted_row(
    pr: int, rid: str, split: str = "derive", opener: str = "cursor"
) -> dict[str, Any]:
    return {
        "id": rid,
        "opener": opener,
        "pr": pr,
        "title": "ignored",
        "path": "a.py",
        "line": 4,
        "commit": REVIEWED,
        "merge_base": MB,
        "fix": FIX,
        "split": split,
        "url": f"u{pr}{rid}",
        "body": "text",
        "first_reply": "Fixed in abcdef1.",
        "disposition": "accepted",
        "diff_chars_all": 9,
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
