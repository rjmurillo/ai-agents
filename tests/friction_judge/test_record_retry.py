"""Re-running the file and record steps of one cycle after a partial failure."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, override

import pytest

from scripts.friction_judge import cycle, ledger, scorers
from scripts.friction_judge.github_io import GitHubError, LabelError
from tests.friction_judge.fake_github import (
    CONFIG,
    LEDGER_TITLE,
    UNLABELED_NUMBER,
    FakeGitHub,
    UnlabeledGitHub,
    admit_ledger,
    cycle_record,
    ledger_issue,
    secret_file,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from scripts.friction_judge.schema import (
        CycleRecord,
        FilingPlan,
        SampleRow,
        ScorerConfig,
        ScriptData,
    )

NOW = datetime(2026, 12, 18, tzinfo=UTC)
ABORT_TOKENS = 999
ORDER_EXIT = 1
GITHUB_EXIT = 3


class AbortIssueDown(FakeGitHub):
    # Posts ledger records, but cannot create the abort issue while ``down``.
    def __init__(self) -> None:
        super().__init__()
        self.down = True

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
        if self.down and "aborted" in title:
            message = "abort issue down"
            raise GitHubError(message)
        return super().new_issue(
            title=title, body_file=body_file, labels=labels, blocked_by=blocked_by, signal=signal
        )


class AbortUnlabeled(FakeGitHub):
    # Creates the abort issue but cannot label it while ``labels_down``.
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
        aborting = self.labels_down and "aborted" in title
        created = super().new_issue(
            title=title,
            body_file=body_file,
            labels=[] if aborting else labels,
            blocked_by=blocked_by,
            signal=signal,
        )
        if aborting:
            message = "labels down"
            raise LabelError(int(created["number"]), message)
        return created

    @override
    def set_labels(self, number: int, labels: Sequence[str]) -> None:
        if self.labels_down:
            raise LabelError(number, "labels down")
        super().set_labels(number, labels)


def _file(gh: FakeGitHub, run_dir: Path, *, dry_run: bool = False) -> FilingPlan:
    return cycle.file_findings(
        CONFIG, gh, run_dir, dry_run=dry_run, duplicates={}, file_anyway=set()
    )


def _ledger_with_cheap_prior(gh: FakeGitHub, run_dir: Path) -> int:
    # A ledger whose prior cycle found 5 tokens of friction, so a costly scan aborts.
    number = gh.new_issue(
        title=LEDGER_TITLE,
        body_file=secret_file(run_dir / "l.md"),
        labels=["friction-judge"],
        blocked_by="",
        signal="",
    )["number"]
    prior = cycle_record(
        cycle_id="c0",
        new_filed=[1],
        friction_tokens=5,
        window_end="2026-12-11T00:00:00Z",
        decision={"action": "continue", "cadence_minutes": 360, "reason": "no rule fired"},
    )
    gh.comments[number] = [{"author": "judge", "body": ledger.render_record(prior)}]
    admit_ledger(run_dir, int(number))
    return int(number)


def _records(gh: FakeGitHub, number: int) -> list[CycleRecord]:
    return ledger.parse_records(gh.comments[number], "judge")


def _abort_issues(gh: FakeGitHub) -> list[int]:
    return [n for n, i in gh.issues.items() if "friction-key: judge:abort" in i["body"]]


def test_a_source_reads_again_from_the_first_cycle_it_missed() -> None:
    ok = {"hub": "ok", "actions": "ok", "transcripts": "ok"}
    down = {**ok, "transcripts": "unavailable: x"}
    history = [
        cycle_record(window_start="2026-12-15T00:00:00Z", window_end="2026-12-16T00:00:00Z"),
        cycle_record(
            window_start="2026-12-16T00:00:00Z", window_end="2026-12-17T00:00:00Z", sources=down
        ),
    ]
    history[0]["sources"] = ok
    start = datetime(2026, 12, 17, tzinfo=UTC)
    starts = cycle.source_starts(CONFIG, history, start, NOW)
    expect_equal(starts["hub"], start)
    expect_equal(starts["transcripts"], datetime(2026, 12, 16, tzinfo=UTC))

    long_ago = [cycle_record(window_start="2026-01-01T00:00:00Z", sources=down)]
    floor = cycle.source_starts(CONFIG, long_ago, start, NOW)["transcripts"]
    expect_equal(NOW - floor, timedelta(hours=CONFIG["window"]["max_hours"]))


def test_a_dry_pass_between_real_passes_keeps_the_filed_issues(run_dir: Path) -> None:
    gh = FakeGitHub()
    first = _file(gh, run_dir)["filed"]
    _file(gh, run_dir, dry_run=True)
    again = _file(gh, run_dir)
    expect_equal(again["filed"], first)
    expect_equal(again["duplicates"], {})
    expect_equal(len(gh.created), len(first))


def test_a_retry_labels_an_issue_the_first_pass_left_unlabeled(run_dir: Path) -> None:
    gh = UnlabeledGitHub()
    with pytest.raises(cycle.CycleError):
        _file(gh, run_dir)
    with pytest.raises(cycle.CycleError, match="no label") as refused:
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect_equal(refused.value.code, ORDER_EXIT)

    gh.labels_down = False
    plan = _file(gh, run_dir)
    expect_equal(gh.issues[UNLABELED_NUMBER]["labels"], [CONFIG["label"]])
    expect_equal(plan["unlabeled"], {})
    expect(UNLABELED_NUMBER in plan["filed"].values(), "the retry forgot the first issue")


def test_a_label_failure_on_retry_keeps_the_issue_pending(run_dir: Path) -> None:
    gh = UnlabeledGitHub()
    with pytest.raises(cycle.CycleError):
        _file(gh, run_dir)
    with pytest.raises(cycle.CycleError) as caught:
        _file(gh, run_dir)
    expect_equal(caught.value.code, GITHUB_EXIT)
    filing = json.loads((run_dir / "filing.json").read_text(encoding="utf-8"))
    expect_equal(list(filing["unlabeled"].values()), [UNLABELED_NUMBER])


def test_a_record_retry_returns_the_committed_decision(run_dir: Path) -> None:
    gh = FakeGitHub()
    _file(gh, run_dir)
    first = cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    again = cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect_equal(again["decision"], first["decision"])
    expect_equal(len(_records(gh, first["ledger_issue"])), 1)


def test_an_abort_is_recorded_before_its_issue_is_filed(run_dir: Path, tmp_path: Path) -> None:
    gh = AbortIssueDown()
    number = _ledger_with_cheap_prior(gh, run_dir)
    _file(gh, run_dir)
    with pytest.raises(cycle.CycleError) as caught:
        cycle.record(CONFIG, gh, run_dir, scan_tokens=ABORT_TOKENS, now=NOW)
    expect_equal(caught.value.code, GITHUB_EXIT)
    expect_equal(_records(gh, number)[-1]["decision"]["action"], "abort")
    (tmp_path / "next").mkdir()
    with pytest.raises(cycle.CycleError, match="records an abort"):
        cycle.scan(CONFIG, gh, tmp_path / "next", NOW, {})

    gh.down = False
    retried = cycle.record(CONFIG, gh, run_dir, scan_tokens=ABORT_TOKENS, now=NOW)
    expect_equal(retried["decision"]["action"], "abort")
    expect_equal(_abort_issues(gh), [retried["abort_issue"]])
    cycle.record(CONFIG, gh, run_dir, scan_tokens=ABORT_TOKENS, now=NOW)
    expect_equal(len(_abort_issues(gh)), 1)
    expect_equal(len(_records(gh, number)), 2)


def test_an_unlabeled_abort_issue_is_labeled_on_retry_not_filed_again(run_dir: Path) -> None:
    gh = AbortUnlabeled()
    _ledger_with_cheap_prior(gh, run_dir)
    _file(gh, run_dir)
    with pytest.raises(cycle.CycleError):
        cycle.record(CONFIG, gh, run_dir, scan_tokens=ABORT_TOKENS, now=NOW)
    [first] = _abort_issues(gh)

    gh.labels_down = False
    retried = cycle.record(CONFIG, gh, run_dir, scan_tokens=ABORT_TOKENS, now=NOW)
    expect_equal(_abort_issues(gh), [first])
    expect_equal(retried["abort_issue"], first)
    expect_equal(gh.issues[first]["labels"], [CONFIG["label"]])


def test_the_scorer_reads_sessions_from_the_transcript_catch_up_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    down = {"hub": "ok", "actions": "ok", "transcripts": "unavailable: x"}
    missed = cycle_record(
        window_start="2026-12-16T00:00:00Z",
        window_end="2026-12-17T00:00:00Z",
        sources=down,
        decision={"action": "continue", "cadence_minutes": 360, "reason": "no rule fired"},
    )
    gh = ledger_issue({"author": "judge", "body": ledger.render_record(missed)})
    starts: list[str] = []

    def record_start(
        _samples: list[tuple[Path, str]],
        _run_dir: Path,
        start: str,
        _end: str,
        _scorer: ScorerConfig,
    ) -> list[SampleRow]:
        starts.append(start)
        return []

    monkeypatch.setattr(scorers, "write_samples", record_start)
    cycle.scan(CONFIG, gh, tmp_path, NOW, {})
    expect_equal(starts, ["2026-12-16T00:00:00"] * len(CONFIG["scorers"]))
