"""Cycle steps (file, record, scan) against a fake GitHub."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from scripts.factory.violations_ledger import read_entries
from scripts.friction_judge import cycle, ledger
from scripts.friction_judge.findings import read_findings, write_findings
from scripts.friction_judge.github_io import REPO_ROOT
from scripts.friction_judge.transcripts import scan_transcript
from tests.friction_judge.fake_github import (
    CONFIG,
    KNOWN_TOKENS,
    LEDGER_ISSUE,
    LEDGER_TITLE,
    UNLABELED_NUMBER,
    FakeGitHub,
    UnlabeledGitHub,
    admit_ledger,
    cycle_record,
    ledger_issue,
    ledger_with_cheap_prior,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

NOW = datetime(2026, 12, 18, tzinfo=UTC)
ABORT_TOKENS = 999
GITHUB_EXIT = 3
ABORT_EXIT = 1
DUPLICATE_ISSUE = 42


def test_file_dedupes_by_key_and_holds_possible_duplicates(run_dir: Path) -> None:
    gh = FakeGitHub(
        {
            7: {
                "title": "x",
                "labels": ["friction"],
                "body": "<!-- friction-key: actions:red:known -->",
            }
        },
        {"possible dup": [DUPLICATE_ISSUE]},
    )
    plan = cycle.file_findings(CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set())
    expect_equal(plan["duplicates"], {"actions:red:known": 7})
    expect_equal(plan["possible_duplicates"], {"actions:red:maybe": [DUPLICATE_ISSUE]})
    expect_equal(plan["filed"], {"actions:red:fresh": None})
    expect_equal(gh.created, [])

    plan = cycle.file_findings(
        CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway={"actions:red:maybe"}
    )
    expect_equal(sorted(plan["filed"]), ["actions:red:fresh", "actions:red:maybe"])
    expect(
        all(
            c["labels"] == ["friction"] and "<!-- friction-key: actions:red:" in c["body"]
            for c in gh.created
        ),
        "a filed issue lacks the friction label or the key marker",
    )


def test_file_takes_a_named_duplicate(run_dir: Path) -> None:
    gh = FakeGitHub(search_hits={"possible dup": [DUPLICATE_ISSUE]})
    plan = cycle.file_findings(
        CONFIG,
        gh,
        run_dir,
        dry_run=True,
        duplicates={"actions:red:maybe": DUPLICATE_ISSUE},
        file_anyway=set(),
    )
    expect_equal(plan["duplicates"]["actions:red:maybe"], DUPLICATE_ISSUE)


@pytest.mark.parametrize("open_issue", [False, True])
def test_filer_uses_the_seeded_key_for_current_friction(run_dir: Path, *, open_issue: bool) -> None:
    findings_file = run_dir / "findings.json"
    findings, meta = read_findings(findings_file)
    entry = next(row for row in read_entries() if row["id"] == "V001")
    key = entry["friction_key"]
    findings[0].key = key
    meta["violations"] = [entry]
    write_findings(findings_file, findings[:1], meta)
    marker = f"<!-- friction-key: {key} -->"
    original_issue = 8278
    gh = FakeGitHub(
        {original_issue: {"title": "Settlement sweep", "labels": ["friction"], "body": marker}}
        if open_issue
        else {}
    )
    plan = cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    if open_issue:
        expect_equal(plan["duplicates"], {key: original_issue})
        expect_equal(gh.created, [])
        return
    [created] = gh.created
    expect(marker in created["body"], "the issue lost its friction key")
    expect("Related factory violation `V001`" in created["body"], "the issue omits the violation")
    expect(
        "- failed_runs: 4\n- total_runs: 5" in created["body"],
        "historical data changed the run counts",
    )


def test_file_reports_github_failure(run_dir: Path) -> None:
    gh = FakeGitHub()
    gh.fail = True
    with pytest.raises(cycle.CycleError) as caught:
        cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    expect_equal(caught.value.code, GITHUB_EXIT)


def test_an_issue_left_without_labels_is_recorded_as_filed(run_dir: Path) -> None:
    gh = UnlabeledGitHub()
    with pytest.raises(cycle.CycleError):
        cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    filing = json.loads((run_dir / "filing.json").read_text(encoding="utf-8"))
    expect_equal(list(filing["filed"].values()), [77])


def test_record_needs_the_file_step(run_dir: Path) -> None:
    with pytest.raises(cycle.CycleError, match="file step"):
        cycle.record(CONFIG, FakeGitHub(), run_dir, scan_tokens=1, now=NOW)


def test_record_refuses_a_dry_run_filing(run_dir: Path) -> None:
    gh = FakeGitHub()
    cycle.file_findings(CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set())
    with pytest.raises(cycle.CycleError, match="dry run") as caught:
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect_equal(caught.value.code, ABORT_EXIT)
    expect_equal(gh.comments, {})
    preview = cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW, dry_run=True)
    expect("ledger_issue" not in preview, "a dry-run record wrote a ledger issue")


def test_record_refuses_a_filing_that_did_not_finish(run_dir: Path) -> None:
    gh = FakeGitHub()
    gh.fail = True
    with pytest.raises(cycle.CycleError):
        cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    gh.fail = False
    with pytest.raises(cycle.CycleError, match="did not finish") as caught:
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect_equal(caught.value.code, ABORT_EXIT)
    expect_equal(gh.comments, {})


def test_a_ledger_left_unlabeled_is_labeled_on_retry_not_made_again(run_dir: Path) -> None:
    cycle.file_findings(
        CONFIG, FakeGitHub(), run_dir, dry_run=False, duplicates={}, file_anyway=set()
    )
    gh = UnlabeledGitHub()
    with pytest.raises(cycle.CycleError):
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect((run_dir / "ledger.json").is_file(), "the unlabeled ledger number was not kept")
    gh.labels_down = False
    result = cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    ledgers = [n for n, issue in gh.issues.items() if issue["title"] == LEDGER_TITLE]
    expect_equal(ledgers, [result["ledger_issue"]])
    expect_equal(gh.issues[result["ledger_issue"]]["labels"], ["friction-judge"])


def test_a_closed_pending_ledger_is_not_reused(run_dir: Path) -> None:
    cycle.file_findings(
        CONFIG, FakeGitHub(), run_dir, dry_run=False, duplicates={}, file_anyway=set()
    )
    gh = UnlabeledGitHub()
    with pytest.raises(cycle.CycleError):
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    gh.labels_down = False
    gh.closed.add(UNLABELED_NUMBER)
    with pytest.raises(cycle.CycleError, match="ledger changed") as caught:
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect_equal(caught.value.code, ABORT_EXIT)
    expect_equal(gh.comments, {})


def test_record_creates_the_ledger_and_appends_the_cycle(run_dir: Path) -> None:
    gh = FakeGitHub()
    cycle.file_findings(
        CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway={"actions:red:maybe"}
    )
    result = cycle.record(CONFIG, gh, run_dir, scan_tokens=10, now=NOW)
    ledger_issue = result["ledger_issue"]
    expect_equal(gh.issues[ledger_issue]["labels"], ["friction-judge"])
    [stored] = ledger.parse_records(gh.comments[ledger_issue], "judge")
    expect_equal(stored["friction_tokens"], KNOWN_TOKENS)
    expect_equal(stored["new_filed"], [1000, 1001, 1002])
    expect_equal(stored["decision"]["action"], "continue")


def test_record_files_one_abort_issue(run_dir: Path) -> None:
    gh = FakeGitHub()
    number = ledger_with_cheap_prior(gh, run_dir)
    cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    result = cycle.record(CONFIG, gh, run_dir, scan_tokens=ABORT_TOKENS, now=NOW)
    expect_equal(result["decision"]["action"], "abort")
    abort = gh.issues[result["abort_issue"]]
    expect_equal(abort["labels"], ["friction", "friction:unmeasured"])
    expect(
        f"{ABORT_TOKENS} tokens" in abort["body"], "the abort issue does not state the scan cost"
    )
    expect(f"close ledger #{number}" in abort["body"], "the abort issue does not name the recovery")


def test_scan_refuses_after_an_abort(tmp_path: Path) -> None:
    aborted = cycle_record(
        decision={"action": "abort", "cadence_minutes": 360, "reason": "r"},
    )
    gh = ledger_issue({"author": "judge", "body": ledger.render_record(aborted)})
    with pytest.raises(cycle.CycleError, match=f"close ledger #{LEDGER_ISSUE}") as caught:
        cycle.scan(CONFIG, gh, tmp_path / "a", NOW, {})
    expect_equal(caught.value.code, ABORT_EXIT)

    gh.closed.add(LEDGER_ISSUE)
    (tmp_path / "c").mkdir()
    reopened = cycle.scan(CONFIG, gh, tmp_path / "c", NOW, {})
    expect_equal(reopened["cadence_minutes"], CONFIG["cadence"]["initial_minutes"])
    gh.closed.discard(LEDGER_ISSUE)

    gh.comments[LEDGER_ISSUE][0]["author"] = "mallory"
    (tmp_path / "b").mkdir()
    result = cycle.scan(CONFIG, gh, tmp_path / "b", NOW, {})
    expect_equal(result["ledger_issue"], LEDGER_ISSUE)


def test_scan_clamps_a_recorded_cadence_and_future_window(tmp_path: Path) -> None:
    record = cycle_record(
        window_end="2099-01-01T00:00:00Z",
        decision={"action": "continue", "cadence_minutes": 1, "reason": "no rule fired"},
    )
    gh = ledger_issue({"author": "judge", "body": ledger.render_record(record)})
    result = cycle.scan(CONFIG, gh, tmp_path, NOW, {})
    expect_equal(result["cadence_minutes"], CONFIG["cadence"]["initial_minutes"])
    expect_equal(result["window_start"], result["window_end"])
    expect_equal(result["window_end"], "2026-12-18T00:00:00Z")


def test_ledger_remembers_a_duplicate_while_its_issue_is_open(run_dir: Path) -> None:
    record = cycle_record(
        duplicates={"actions:red:maybe": DUPLICATE_ISSUE},
        decision={"action": "continue", "cadence_minutes": 360, "reason": "no rule fired"},
    )
    gh = FakeGitHub(
        {LEDGER_ISSUE: {"title": LEDGER_TITLE, "labels": ["friction-judge"], "body": ""}},
        {"possible dup": [DUPLICATE_ISSUE]},
    )
    gh.comments[LEDGER_ISSUE] = [{"author": "judge", "body": ledger.render_record(record)}]
    plan = cycle.file_findings(CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set())
    expect_equal(plan["duplicates"]["actions:red:maybe"], DUPLICATE_ISSUE)
    gh.closed.add(DUPLICATE_ISSUE)
    plan = cycle.file_findings(CONFIG, gh, run_dir, dry_run=True, duplicates={}, file_anyway=set())
    expect_equal(plan["possible_duplicates"]["actions:red:maybe"], [DUPLICATE_ISSUE])


def test_a_second_filing_pass_keeps_the_first_pass_issues(run_dir: Path) -> None:
    gh = FakeGitHub(search_hits={"possible dup": [DUPLICATE_ISSUE]})
    first = cycle.file_findings(
        CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set()
    )
    second = cycle.file_findings(
        CONFIG,
        gh,
        run_dir,
        dry_run=False,
        duplicates={"actions:red:maybe": 1000},
        file_anyway=set(),
    )
    filed = {"actions:red:known": 1000, "actions:red:fresh": 1001}
    expect_equal(first["filed"], filed)
    expect_equal(second["filed"], filed)
    expect_equal(second["duplicates"], {"actions:red:maybe": 1000})
    expect_equal(len(gh.created), 2)


def test_scan_marks_each_missing_source_unavailable(tmp_path: Path) -> None:
    result = cycle.scan(CONFIG, FakeGitHub(), tmp_path, datetime(2026, 12, 18, 6, tzinfo=UTC), {})
    expect_equal(result["window_start"], "2026-12-11T06:00:00Z")
    expect(
        all(state.startswith("unavailable") for state in result["sources"].values()),
        f"a source did not report unavailable: {result['sources']}",
    )
    expect_equal(result["findings"], 0)


def test_run_dir_must_be_outside_the_repo_and_empty(tmp_path: Path) -> None:
    with pytest.raises(cycle.CycleError, match="inside the repository"):
        cycle.prepare_run_dir(REPO_ROOT / "tmp-run")
    (tmp_path / "x").write_text("", encoding="utf-8")
    with pytest.raises(cycle.CycleError, match="not empty"):
        cycle.prepare_run_dir(tmp_path)


def test_a_host_without_transcripts_has_no_scan_transcript(tmp_path: Path) -> None:
    found = scan_transcript({"ROOT": str(tmp_path)}, tmp_path / "repo", "ROOT")
    expect(found is None, f"found a transcript at {found}")


def test_only_one_transcript_written_since_the_start_is_charged(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    folder = tmp_path / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(repo))
    folder.mkdir(parents=True)
    (folder / "old.jsonl").write_text("{}\n", encoding="utf-8")
    os.utime(folder / "old.jsonl", (0, 0))
    started = datetime.fromtimestamp(1, UTC)
    (folder / "mine.jsonl").write_text("{}\n", encoding="utf-8")
    found = scan_transcript({"ROOT": str(tmp_path)}, repo, "ROOT", started)
    expect_equal(found, folder / "mine.jsonl")
    (folder / "other.jsonl").write_text("{}\n", encoding="utf-8")
    shared = scan_transcript({"ROOT": str(tmp_path)}, repo, "ROOT", started)
    expect(shared is None, "a checkout shared by two sessions charged one of them")


@pytest.mark.parametrize("scanned", [LEDGER_ISSUE, None])
def test_record_refuses_a_ledger_that_changed_since_scan(
    run_dir: Path, scanned: int | None
) -> None:
    gh = FakeGitHub() if scanned else ledger_issue()
    if scanned:
        admit_ledger(run_dir, scanned)
    cycle.file_findings(CONFIG, gh, run_dir, dry_run=False, duplicates={}, file_anyway=set())
    with pytest.raises(cycle.CycleError, match="ledger changed") as caught:
        cycle.record(CONFIG, gh, run_dir, scan_tokens=1, now=NOW)
    expect_equal(caught.value.code, ABORT_EXIT)
    expect_equal(gh.comments, {})
