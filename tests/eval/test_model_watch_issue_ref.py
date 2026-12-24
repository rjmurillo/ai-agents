"""Tests for `--file-issues-ref`: issues are filed only from the named ref, else report only."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.eval.model_watch_helpers import (
    catalog,
    read_markdown,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.eval.model_watch_recorders import RecordingRun
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

ONE = catalog(**{"claude-opus-5-6": "2026-12-21"})
MAIN = "refs/heads/main"
ARGV = ("--file-issues", "--file-issues-ref", MAIN)


def gh_writes(run: RecordingRun) -> list[list[str]]:
    return [c for c in run.calls if c[:2] == ["gh", "issue"] and c[2] in {"create", "edit"}]


def test_the_default_ref_files_the_issue(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(environ={"GITHUB_REF": MAIN})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *ARGV, run=run), 0)
    expect_equal(len(gh_writes(run)), 1)
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "filed")
    expect("notes" not in read_report(tmp_path), "no note on the target ref")


def test_another_ref_is_report_only_and_says_why(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(environ={"GITHUB_REF": "refs/heads/feat/x"})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", *ARGV, run=run), 0)
    expect_equal([c for c in run.calls if c[0] == "gh"], [])
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "none")
    expected = "issues not filed: this run is on `refs/heads/feat/x`, not `refs/heads/main`"
    expect_equal(read_report(tmp_path)["notes"], [expected])
    expect(f"Note: {expected}" in read_markdown(tmp_path), "report.md carries the note")
    expect_equal(rows_of(tmp_path)[0]["status"], "RAN")


def test_an_unset_ref_is_report_only(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *ARGV, run=run), 0)
    expect_equal([c for c in run.calls if c[0] == "gh"], [])
    expect("this run is on an unknown ref" in read_report(tmp_path)["notes"][0], "names no ref")


def test_without_the_ref_option_issues_are_filed_as_before(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(environ={"GITHUB_REF": "refs/heads/feat/x"})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--file-issues", run=run), 0)
    expect_equal(len(gh_writes(run)), 1)


def test_a_schedule_event_files_even_without_a_matching_ref(tmp_path: Path) -> None:
    """GitHub runs a schedule on the default branch, so the event alone allows filing."""
    write_baseline(tmp_path)
    run = RecordingRun(environ={"GITHUB_EVENT_NAME": "schedule", "GITHUB_REF": ""})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *ARGV, run=run), 0)
    expect_equal(len(gh_writes(run)), 1)
    expect("notes" not in read_report(tmp_path), "a schedule run needs no note")


def test_a_dispatch_on_another_ref_stays_report_only(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    environ = {"GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/topic"}
    run = RecordingRun(environ=environ)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *ARGV, run=run), 0)
    expect_equal(gh_writes(run), [])
