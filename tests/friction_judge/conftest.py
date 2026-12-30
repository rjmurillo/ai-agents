"""Fixtures shared by the friction judge cycle tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import queue_health, recurrence
from scripts.friction_judge.findings import Cost, Finding, write_findings
from scripts.friction_judge.review_rate import Rates
from tests.friction_judge.fake_github import KNOWN_TOKENS, recurrence_state
from tests.friction_judge.pattern_judge import Judge

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.review_rate import MonthRate
    from scripts.friction_judge.schema import ScanMeta


def make_finding(key: str, terms: list[str], tokens: int | None = None) -> Finding:
    return Finding(
        key=key,
        friction_class="agent-tool",
        title=key,
        source="actions",
        cost=Cost("failed_requests", 4, tokens),
        root_cause="r",
        fix_detail=".github/workflows/x.yml",
        counts={"failed_runs": 4, "total_runs": 5},
        ids=["1001"],
        first_seen="2026-12-12T00:00:00Z",
        last_seen="2026-12-13T00:00:00Z",
        search_terms=terms,
    )


@pytest.fixture(autouse=True)
def _no_merged_pull_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    # ``queue`` searches merged pull requests through ``gh``, past the injected runner.
    # ``test_review_rate.py`` covers that read.
    november: MonthRate = {
        "month": "2026-11",
        "merged": 10,
        "changes_requested": 1,
        "rate": 0.1,
        "truncated": False,
    }
    monkeypatch.setattr(queue_health, "read_rates", lambda _owner, _repo, _now: Rates([november]))


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    path = tmp_path / "run"
    path.mkdir(mode=0o700)
    meta: ScanMeta = {
        "window_start": "2026-12-11T00:00:00Z",
        "window_end": "2026-12-18T00:00:00Z",
        "cadence_minutes": 360,
        "ledger_issue": None,
        "sources": {"hub": "ok", "actions": "ok", "transcripts": "ok"},
        "sessions_read": 0,
    }
    write_findings(
        path / "findings.json",
        [
            make_finding("actions:red:known", ["red"], tokens=KNOWN_TOKENS),
            make_finding("actions:red:fresh", ["fresh thing"]),
            make_finding("actions:red:maybe", ["possible dup"]),
        ],
        meta,
    )
    recurrence.write_state(path, recurrence_state())
    return path


@pytest.fixture
def factory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Judge:
    return Judge(tmp_path, monkeypatch)
