"""Shared builders and a GitHub fake for the factory loop tests."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.factory import loop_github as github
from scripts.factory import loop_ledger
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT

REAL_CONFIG: dict[str, Any] = load_blueprint(DEFAULT_BLUEPRINT)["config"]
CYCLE_MARKER: str = REAL_CONFIG["cycle_marker"]
ATTEMPT_MARKER: str = REAL_CONFIG["attempt_marker"]
LEDGER_TITLE: str = REAL_CONFIG["ledger_issue_title"]

CONFIG: dict[str, Any] = {
    "cadence_minutes": 240,
    "issue_label": "friction",
    "ledger_issue_title": "Ledger",
    "ledger_label": "factory-loop",
    "cycle_marker": "<!-- cycle -->",
    "attempt_marker": "<!-- attempt -->",
    "min_failed_runs": 10,
    "abort_after_cycles_without_pr": 2,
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
}


def fenced(**overrides: Any) -> str:
    payload = {
        "friction_class": "flaky-ci",
        "metric": "retries per run",
        "failed_runs": 12,
        "cost": {"tokens": 100000, "wall_minutes": 5, "retries": 3, "blocked_hours": 0.5},
        "evidence": ["run 1", "run 2"],
        "suspected_root_cause": "cache miss",
    }
    payload.update(overrides)
    return "Summary\n\n```friction-finding\n" + json.dumps(payload) + "\n```\n"


def issue(
    number: int, body: str | None, created: str = "2026-01-01T00:00:00Z", **extra: Any
) -> dict:
    return {
        "number": number,
        "title": f"issue {number}",
        "html_url": f"https://example.test/{number}",
        "created_at": created,
        "body": body,
        **extra,
    }


def record(cycle: int, outcome: str, prs: list[str] | None = None) -> dict[str, Any]:
    if prs is None:
        prs = ["https://example.test/pr/1"] if outcome == "pr" else []
    return {
        "cycle": cycle,
        "started_at": "2026-01-01T00:00:00Z",
        "worked": [1],
        "prs": prs,
        "outcome": outcome,
        "scoreboard": {},
    }


def records(*outcomes: str) -> list[dict[str, Any]]:
    return [record(i + 1, outcome) for i, outcome in enumerate(outcomes)]


def cycle_comment(
    rec: dict[str, Any],
    comment_id: int = 1,
    marker: str = CYCLE_MARKER,
    association: str = "OWNER",
) -> dict[str, Any]:
    return {
        "id": comment_id,
        "author_association": association,
        "body": loop_ledger.render_cycle_comment(rec, marker),
    }


def claim_comment(
    started_at: str, comment_id: int = 50, association: str = "OWNER"
) -> dict[str, Any]:
    body = (
        f"{loop_ledger.CLAIM_MARKER}\n```json\n" + json.dumps({"started_at": started_at}) + "\n```"
    )
    return {"id": comment_id, "author_association": association, "body": body}


def ledger_comments(*outcomes: str) -> list[dict[str, Any]]:
    return [cycle_comment(r, i) for i, r in enumerate(records(*outcomes), start=1)]


def write_record(tmp_path: Path, rec: dict[str, Any]) -> Path:
    path = tmp_path / "record.json"
    path.write_text(json.dumps(rec), encoding="utf-8")
    return path


class FakeGitHub:
    """Replaces every GitHub call the ledger and claim commands make."""

    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        comments: list[dict[str, Any]],
        exists: bool = True,
        state: str = "open",
    ) -> None:
        self.comments = comments
        self.posted: list[tuple[int, str]] = []
        self.labels: list[str] = []
        self.created: list[str] = []
        self.issues: list[dict[str, Any]] = []
        if exists:
            self.issues.append(
                {
                    "number": 7,
                    "title": LEDGER_TITLE,
                    "html_url": "u",
                    "state": state,
                    "author_association": "OWNER",
                }
            )
        monkeypatch.setattr(
            github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r")
        )
        monkeypatch.setattr(github, "fetch_issues", lambda o, r, label, state: self.issues)
        monkeypatch.setattr(github, "fetch_comments", lambda o, r, n: self.comments)
        monkeypatch.setattr(github, "create_issue_comment", self._post)
        monkeypatch.setattr(github, "ensure_label", lambda o, r, label: self.labels.append(label))
        monkeypatch.setattr(github, "create_issue", self._create)

    def _post(self, owner: str, repo: str, number: int, body: str) -> dict[str, Any]:
        self.posted.append((number, body))
        return {"html_url": "https://example.test/c/1"}

    def _create(self, owner: str, repo: str, title: str, body: str, label: str) -> dict[str, Any]:
        self.created.append(title)
        return {"number": 7}


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.test",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=cwd,
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
