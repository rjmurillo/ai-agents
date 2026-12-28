"""A fake GitHub and the shared fixtures for the friction judge cycle tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NotRequired, TypedDict, Unpack, override

from scripts.friction_judge import cycle, ledger, recurrence
from scripts.friction_judge.findings import read_findings, write_findings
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
        Recurrence,
        RunRow,
        ScoredRow,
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
        self.closed_at: dict[int, str] = {}
        self.edited: list[int] = []

    @override
    def list_issues(
        self, *, label: str | None = None, search: str | None = None, state: str = "open"
    ) -> list[IssueRow]:
        if self.fail:
            raise GitHubError(LIST_FAILURE)
        if search is not None and search.startswith("author:"):
            # The judge looks for a closed ledger by its author.
            author = search.removeprefix("author:").split()[0]
            rows = self.list_issues(label=CONFIG["ledger"]["label"], state=state)
            return [row for row in rows if row.get("author") == author]
        if search is not None:
            return [
                {"number": n}
                for term, numbers in self.search_hits.items()
                if term in search
                for n in numbers
            ]
        return [
            {
                "number": n,
                "title": i["title"],
                "author": i.get("author", "judge"),
                "closedAt": self.closed_at.get(n),
            }
            for n, i in self.issues.items()
            if label in i["labels"] and (n in self.closed) == (state == "closed")
        ]

    def close(self, number: int, when: str) -> None:
        self.closed.add(number)
        self.closed_at[number] = when

    @override
    def issue_context(self, number: int) -> ScriptData:
        issue = self.issues[number]
        return {
            "number": number,
            "body": issue["body"],
            "labels": issue["labels"],
            "state": self.issue_state(number),
        }

    @override
    def edit_body(self, number: int, body_file: Path) -> ScriptData:
        expect_equal(oct(body_file.stat().st_mode & 0o777), FILE_MODE)
        self.issues[number]["body"] = body_file.read_text(encoding="utf-8")
        self.edited.append(number)
        return {}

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
    def set_labels(self, number: int, labels: Sequence[str]) -> None:
        self.issues[number]["labels"] = list(labels)

    @override
    def comment(self, number: int, body_file: Path) -> ScriptData:
        body = body_file.read_text(encoding="utf-8")
        self.comments.setdefault(number, []).append({"author": "judge", "body": body})
        return {}

    @override
    def workflow_runs(
        self,
        *,
        branch: str,
        status: str,
        workflow: str | None = None,
        limit: int = 100,
        page: int = 1,
    ) -> list[RunRow]:
        raise GitHubError(RUNS_FAILURE)


class UnlabeledGitHub(FakeGitHub):
    # Creates the issue, then fails to label it until ``labels_down`` is False.
    def __init__(self) -> None:
        super().__init__()
        self.labels_down = True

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
        if not self.labels_down:
            return super().new_issue(
                title=title,
                body_file=body_file,
                labels=labels,
                blocked_by=blocked_by,
                signal=signal,
            )
        body = body_file.read_text(encoding="utf-8")
        self.issues[UNLABELED_NUMBER] = {"title": title, "labels": [], "body": body}
        raise LabelError(UNLABELED_NUMBER, UNLABELED_FAILURE)

    @override
    def set_labels(self, number: int, labels: Sequence[str]) -> None:
        if self.labels_down:
            raise LabelError(number, UNLABELED_FAILURE)
        super().set_labels(number, labels)


CONFIG: Config = json.loads((cycle.DEFAULT_CONFIG).read_text(encoding="utf-8"))
LEDGER_TITLE = CONFIG["ledger"]["title"]


def recurrence_state() -> Recurrence:
    # What ``scan`` writes when no earlier cycle scored a session.
    return {
        "schema_version": recurrence.VERSION,
        "count_start": "2026-12-06T00:00:00Z",
        "count_end": "2026-12-20T00:00:00Z",
        "cycle_start": "2026-12-19T00:00:00Z",
        "restarts": {},
        "rows": [],
    }


def secret_file(path: Path) -> Path:
    path.write_text("ledger", encoding="utf-8")
    path.chmod(0o600)
    return path


def admit_ledger(run_dir: Path, number: int) -> None:
    # Record that the scan saw ledger ``number``, as a real scan does.
    found, meta = read_findings(run_dir / "findings.json")
    meta["ledger_issue"] = number
    write_findings(run_dir / "findings.json", found, meta)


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
    scored: list[ScoredRow]
    recurred: list[int]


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


def ledger_with_cheap_prior(gh: FakeGitHub, run_dir: Path) -> int:
    # A ledger the scan saw, whose prior cycle found 5 tokens of friction, so a costly scan aborts.
    number = int(
        gh.new_issue(
            title=LEDGER_TITLE,
            body_file=secret_file(run_dir / "l.md"),
            labels=["friction-judge"],
            blocked_by="",
            signal="",
        )["number"]
    )
    prior = cycle_record(
        cycle_id="c0",
        new_filed=[1],
        friction_tokens=5,
        window_end="2026-12-11T00:00:00Z",
        decision={"action": "continue", "cadence_minutes": 360, "reason": "no rule fired"},
    )
    gh.comments[number] = [{"author": "judge", "body": ledger.render_record(prior)}]
    admit_ledger(run_dir, number)
    return number
