"""Shared builders, checks, and a GitHub fake for the factory loop tests."""

from __future__ import annotations

import json
import math
from types import SimpleNamespace
from typing import TYPE_CHECKING, NamedTuple, TypeVar, cast

import pytest

from scripts.ci.merge_tree_materialization import run_git
from scripts.factory import loop_github as github
from scripts.factory import loop_ledger
from scripts.factory.loop_config import Config, load_blueprint
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    Comment,
    CycleRecord,
    Issue,
    Json,
    JsonObject,
)
from scripts.factory.loop_github import SearchResult

if TYPE_CHECKING:
    from collections.abc import Collection
    from pathlib import Path

T = TypeVar("T")

REAL_CONFIG: Config = load_blueprint(DEFAULT_BLUEPRINT)["config"]
CYCLE_MARKER: str = REAL_CONFIG["cycle_marker"]
ATTEMPTED_LABEL: str = REAL_CONFIG["state_labels"]["attempted"]
LEDGER_TITLE: str = REAL_CONFIG["ledger_issue_title"]

CONFIG: Config = cast(
    "Config",
    {
        "cadence_minutes": 240,
        "issue_label": "friction",
        "ledger_issue_title": "Ledger",
        "ledger_label": "factory-loop",
        "cycle_marker": "<!-- cycle -->",
        "state_labels": REAL_CONFIG["state_labels"],
        "min_failed_runs": 10,
        "min_failure_rate": 0.5,
        "min_rate_runs": 5,
        "abort_after_cycles_without_pr": 2,
        "judge_format": REAL_CONFIG["judge_format"],
        "cost_ranking": {
            "tokens_per_agent_minute": 50000,
            "minutes_per_retry": 2,
            "minutes_per_blocked_hour": 60,
        },
        "protected_paths": [
            "evals/**",
            ".claude/settings.json",
            ".project-toolkit/factory/**",
            "**/secret.txt",
        ],
        "scoreboard_window_days": 7,
        "scoreboard_metrics": [
            "cost_per_merged_pr_usd",
            "prs_per_1k_usd",
            "agent_hours_per_pr",
            "human_touchpoints_per_merged_pr",
            "revert_rate",
            "scorer_weighted_pass_rate",
            "factory_share_of_merged_prs",
        ],
    },
)

JUDGE = CONFIG["judge_format"]
GIT_IDENTITY = (
    "-c",
    "user.name=t",
    "-c",
    "user.email=t@example.test",
    "-c",
    "commit.gpgsign=false",
)
FIRST_POSTED_ID = 1000
DEFAULT_CREATED = "2026-01-01T00:00:00Z"


def check_equal(actual: T, expected: T, what: str = "value") -> None:
    """Fail the test when ``actual`` differs from ``expected``.

    Args:
        actual: The observed value.
        expected: The wanted value.
        what: A label for the failure message.
    """
    if actual != expected:
        pytest.fail(f"{what}: expected {expected!r}, got {actual!r}")


def check_true(what: str, *, holds: bool) -> None:
    """Fail the test unless ``holds`` is true.

    Args:
        what: A label for the failure message.
        holds: The condition.
    """
    if not holds:
        pytest.fail(f"expected: {what}")


def check_flag(actual: Json, what: str, *, expected: bool) -> None:
    """Fail the test unless ``actual`` is the boolean ``expected``.

    Args:
        actual: The observed value.
        what: A label for the failure message.
        expected: The wanted boolean.
    """
    if actual is not expected:
        pytest.fail(f"{what}: expected {expected!r}, got {actual!r}")


def check_in(needle: T, haystack: Collection[T], what: str = "value") -> None:
    """Fail the test unless ``needle`` is in ``haystack``.

    Args:
        needle: The wanted member.
        haystack: The collection or string to search.
        what: A label for the failure message.
    """
    if needle not in haystack:
        pytest.fail(f"{what}: {needle!r} not found in {haystack!r}")


def check_contains(text: str, *needles: str) -> None:
    """Fail the test unless every needle is a substring of ``text``.

    Args:
        text: The text to search.
        *needles: The wanted substrings.
    """
    missing = [needle for needle in needles if needle not in text]
    if missing:
        pytest.fail(f"expected {missing!r} in {text!r}")


def check_close(actual: float | None, expected: float, what: str = "value") -> None:
    """Fail the test unless two floats are close.

    Args:
        actual: The observed number.
        expected: The wanted number.
        what: A label for the failure message.
    """
    if actual is None or not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9):
        pytest.fail(f"{what}: expected {expected!r}, got {actual!r}")


def fenced(**overrides: Json) -> str:
    payload: dict[str, Json] = {
        "friction_class": "flaky-ci",
        "metric": "retries per run",
        "failed_runs": 12,
        "cost": {"tokens": 100000, "wall_minutes": 5, "retries": 3, "blocked_hours": 0.5},
        "evidence": ["run 1", "run 2"],
        "suspected_root_cause": "cache miss",
    }
    payload.update(overrides)
    return "Summary\n\n```friction-finding\n" + json.dumps(payload) + "\n```\n"


def issue(number: int, body: str | None, created: str = DEFAULT_CREATED, **extra: Json) -> Issue:
    """Build an issue that an owner wrote.

    Args:
        number: The issue number.
        body: The issue body.
        created: The creation time.
        **extra: Fields that replace or extend the defaults.

    Returns:
        The issue.
    """
    return cast(
        "Issue",
        {
            "number": number,
            "title": f"issue {number}",
            "html_url": f"https://example.test/{number}",
            "created_at": created,
            "body": body,
            "author_association": "OWNER",
            **extra,
        },
    )


def comment(body: str | None, association: str | None = "OWNER", comment_id: int = 1) -> Comment:
    return cast("Comment", {"id": comment_id, "body": body, "author_association": association})


PR_URL = "https://example.test/pr/1"


def record_with(cycle: int, outcome: str, prs: list[str]) -> CycleRecord:
    return cast(
        "CycleRecord",
        {
            "cycle": cycle,
            "started_at": DEFAULT_CREATED,
            "worked": [1],
            "prs": prs,
            "outcome": outcome,
            "scoreboard": {},
        },
    )


def record(cycle: int, outcome: str) -> CycleRecord:
    return record_with(cycle, outcome, [PR_URL] if outcome == "pr" else [])


def pr_record(cycle: int) -> CycleRecord:
    """Build a ``pr`` record with the ``shipped`` entry the ledger requires.

    Returns:
        The record.
    """
    rec = record(cycle, "pr")
    rec["shipped"] = [
        {
            "issue": 1,
            "friction_key": "k",
            "pr": PR_URL,
            "pre_count": 12,
            "merged_at": "2026-02-01T00:00:00Z",
        }
    ]
    return rec


def records(*outcomes: str) -> list[CycleRecord]:
    return [record(index + 1, outcome) for index, outcome in enumerate(outcomes)]


def cycle_comment(
    rec: CycleRecord,
    comment_id: int = 1,
    marker: str = CYCLE_MARKER,
    association: str = "OWNER",
) -> Comment:
    return comment(loop_ledger.render_cycle_comment(rec, marker), association, comment_id)


def claim_comment(started_at: Json, comment_id: int = 50, association: str = "OWNER") -> Comment:
    body = f"{loop_ledger.CLAIM_MARKER}\n```json\n{json.dumps({'started_at': started_at})}\n```"
    return comment(body, association, comment_id)


def ledger_comments(*outcomes: str) -> list[Comment]:
    return [cycle_comment(rec, index) for index, rec in enumerate(records(*outcomes), start=1)]


def write_record(tmp_path: Path, rec: CycleRecord) -> Path:
    path = tmp_path / "record.json"
    path.write_text(json.dumps(rec), encoding="utf-8")
    return path


class GhReply(NamedTuple):
    """What ``_run_gh`` returns: the three fields the loop reads."""

    returncode: int
    stdout: str
    stderr: str


class FakeGitHub:
    """Replaces every GitHub call the ledger and claim commands make."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        comments: list[Comment],
        *,
        exists: bool = True,
        state: str = "open",
    ) -> None:
        self.comments = comments
        self.posted: list[tuple[int, str]] = []
        self.labels: list[str] = []
        self.created: list[str] = []
        self.issues: list[Issue] = []
        self.rival_before_post: Comment | None = None
        self.rival_after_post: Comment | None = None
        self.rival_issue: Issue | None = None
        self.merged_prs: list[JsonObject] = []
        if exists:
            self.issues.append(
                cast(
                    "Issue",
                    {
                        "number": 7,
                        "title": LEDGER_TITLE,
                        "html_url": "u",
                        "state": state,
                        "author_association": "OWNER",
                    },
                )
            )
        patches = {
            "resolve_repo_params": lambda: SimpleNamespace(owner="o", repo="r"),
            "fetch_issues": lambda _o, _r, _label, _state: self.issues,
            "fetch_comments": lambda _o, _r, _n: self.comments,
            "create_issue_comment": self._post,
            "ensure_label": lambda _o, _r, label: self.labels.append(label),
            "create_issue": self._create,
            "fetch_merged_prs": lambda *_args, **_kwargs: SearchResult(
                self.merged_prs, 0, incomplete=False
            ),
        }
        for name, replacement in patches.items():
            monkeypatch.setattr(github, name, replacement)

    def _merged(self, *_args: Json, **_kwargs: Json) -> SearchResult:
        return SearchResult(self.merged_prs, len(self.merged_prs), incomplete=False)

    def _post(self, _owner: str, _repo: str, number: int, body: str) -> dict[str, str | int]:
        self.posted.append((number, body))
        comment_id = FIRST_POSTED_ID + len(self.posted)
        if self.rival_before_post is not None:
            self.comments.append(self.rival_before_post)
        self.comments.append(comment(body, "OWNER", comment_id))
        if self.rival_after_post is not None:
            self.comments.append(self.rival_after_post)
        return {"html_url": "https://example.test/c/1", "id": comment_id}

    def _create(
        self, _owner: str, _repo: str, title: str, _body: str, _label: str
    ) -> dict[str, int]:
        self.created.append(title)
        number = 7
        self.issues.append(
            cast(
                "Issue",
                {
                    "number": number,
                    "title": title,
                    "html_url": "u",
                    "state": "open",
                    "author_association": "OWNER",
                },
            )
        )
        if self.rival_issue is not None:
            self.issues.append(self.rival_issue)
        return {"number": number}


def git(cwd: Path, *args: str) -> str:
    """Run git in ``cwd`` with a fixed identity and fail the test when it fails.

    Args:
        cwd: The repository directory.
        *args: The git arguments.

    Returns:
        The stripped standard output.
    """
    result = run_git(cwd, *GIT_IDENTITY, *args)
    if result.returncode:
        pytest.fail(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def printed(capsys: pytest.CaptureFixture[str]) -> dict[str, Json]:
    """Parse the JSON a subcommand printed on standard output.

    Args:
        capsys: The pytest capture fixture.

    Returns:
        The parsed JSON object.
    """
    return cast("dict[str, Json]", json.loads(capsys.readouterr().out))
