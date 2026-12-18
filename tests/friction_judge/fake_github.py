"""A fake GitHub and the shared fixtures for the friction judge cycle tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NotRequired, TypedDict, Unpack, override

from scripts.friction_judge import cycle
from scripts.friction_judge.github_io import GitHub, GitHubError, LabelError
from scripts.friction_judge.schema import CycleRecord
from tests.lib.expectations import expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.friction_judge.schema import (
        CommentRow,
        Config,
        Decision,
        IssueRow,
        RunRow,
        ScriptData,
    )

FILE_MODE = "0o600"
FIRST_ISSUE_NUMBER = 1000
LEDGER_ISSUE = 3
KNOWN_TOKENS = 500
LIST_FAILURE = "boom"
RUNS_FAILURE = "actions down"
UNLABELED_FAILURE = "issue #77 exists without labels"
UNLABELED_NUMBER = 77


class IssueRecord(TypedDict):
    title: str
    labels: list[str]
    body: str
    author: NotRequired[str]


class CreatedIssue(TypedDict):
    number: int
    title: str
    body: str
    labels: list[str]


class FakeGitHub(GitHub):
    def __init__(
        self,
        issues: dict[int, IssueRecord] | None = None,
        search_hits: dict[str, list[int]] | None = None,
    ) -> None:
        super().__init__("o", "r")
        self.issues = issues or {}
        self.search_hits = search_hits or {}
        self.comments: dict[int, list[CommentRow]] = {}
        self.created: list[CreatedIssue] = []
        self.fail = False
        self.closed: set[int] = set()

    @override
    def list_issues(
        self, *, label: str | None = None, search: str | None = None, state: str = "open"
    ) -> list[IssueRow]:
        if self.fail:
            raise GitHubError(LIST_FAILURE)
        if search is not None:
            return [
                {"number": n}
                for term, numbers in self.search_hits.items()
                if term in search
                for n in numbers
            ]
        return [
            {"number": n, "title": i["title"], "author": i.get("author", "judge")}
            for n, i in self.issues.items()
            if label in i["labels"] and n not in self.closed
        ]

    @override
    def issue_state(self, number: int) -> str:
        return "CLOSED" if number in self.closed else "OPEN"

    @override
    def issue_body(self, number: int) -> str:
        return self.issues[number]["body"]

    @override
    def issue_comments(self, number: int) -> list[CommentRow]:
        if number not in self.comments:
            return []
        return self.comments[number]

    @override
    def new_issue(
        self,
        *,
        title: str,
        body_file: Path,
        labels: Sequence[str],
        blocked_by: str,
        signal: str,
    ) -> ScriptData:
        number = FIRST_ISSUE_NUMBER + len(self.created)
        expect_equal(oct(body_file.stat().st_mode & 0o777), FILE_MODE)
        body = body_file.read_text(encoding="utf-8")
        self.created.append(
            {"number": number, "title": title, "body": body, "labels": list(labels)}
        )
        self.issues[number] = {"title": title, "labels": list(labels), "body": body}
        return {"number": number}

    @override
    def comment(self, number: int, body_file: Path) -> ScriptData:
        body = body_file.read_text(encoding="utf-8")
        self.comments.setdefault(number, []).append({"author": "judge", "body": body})
        return {}

    @override
    def workflow_runs(
        self, *, branch: str, status: str, workflow: str | None = None, limit: int = 100
    ) -> list[RunRow]:
        raise GitHubError(RUNS_FAILURE)


class UnlabeledGitHub(FakeGitHub):
    @override
    def new_issue(
        self,
        *,
        title: str,
        body_file: Path,
        labels: Sequence[str],
        blocked_by: str,
        signal: str,
    ) -> ScriptData:
        raise LabelError(UNLABELED_NUMBER, UNLABELED_FAILURE)


CONFIG: Config = json.loads((cycle.DEFAULT_CONFIG).read_text(encoding="utf-8"))
LEDGER_TITLE = CONFIG["ledger"]["title"]


def secret_file(path: Path) -> Path:
    path.write_text("ledger", encoding="utf-8")
    path.chmod(0o600)
    return path


def ledger_issue(comment: CommentRow | None = None) -> FakeGitHub:
    # One open ledger issue (number 3), with one comment on it when given.
    gh = FakeGitHub(
        {LEDGER_ISSUE: {"title": LEDGER_TITLE, "labels": ["friction-judge"], "body": ""}}
    )
    if comment is not None:
        gh.comments[LEDGER_ISSUE] = [comment]
    return gh


class CycleFields(TypedDict, total=False):
    """The keys of a cycle record that a test sets; the rest take defaults."""

    cycle_id: str
    window_start: str
    window_end: str
    cadence_minutes: int
    sources: dict[str, str]
    findings_observed: int
    new_filed: list[int]
    duplicates: dict[str, int]
    possible_duplicates: dict[str, list[int]]
    friction_tokens: int
    scan_tokens: int | None
    decision: Decision
    abort_issue: int
    ledger_issue: int


def cycle_record(**fields: Unpack[CycleFields]) -> CycleRecord:
    record = CycleRecord(
        cycle_id="c",
        window_start="2026-12-11T00:00:00Z",
        window_end="2026-12-18T00:00:00Z",
        cadence_minutes=360,
        sources={"hub": "ok", "actions": "ok", "transcripts": "ok"},
        findings_observed=0,
        new_filed=[],
        duplicates={},
        possible_duplicates={},
        friction_tokens=0,
        scan_tokens=0,
    )
    record.update(fields)
    return record
