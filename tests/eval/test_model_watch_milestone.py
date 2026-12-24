"""Tests for the milestone on a watch issue: the latest open semver title, or a recorded gap."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    Canned,
    StubRun,
    catalog,
    mwv,
    read_markdown,
    read_report,
    registry_dict,
    run_main,
    write_baseline,
)
from tests.eval.model_watch_recorders import RecordingRun
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from model_watch_values import RunResult

ONE = catalog(**{"claude-opus-5-6": "2026-12-21"})
LIVE = ("--live", "--file-issues")


def creates(run: StubRun) -> list[list[str]]:
    return [c for c in run.calls if c[:3] == ["gh", "issue", "create"]]


@pytest.mark.parametrize(
    ("titles", "chosen"),
    [("0.9.0\n1.10.0\nv1.2.0\nnightly\n", "1.10.0"), ("v2.0.0\n1.99.0\n", "v2.0.0")],
)
def test_the_latest_open_semver_milestone_goes_on_the_issue(
    tmp_path: Path, titles: str, chosen: str
) -> None:
    write_baseline(tmp_path)
    run = StubRun(Canned(gh_titles=titles))
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--file-issues", run=run), 0)
    (create,) = creates(run)
    expect_equal(create[create.index("--milestone") + 1], chosen)
    expect("notes" not in read_report(tmp_path), "nothing to record when a milestone resolved")


def test_one_lookup_serves_the_claim_and_every_later_create(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    lookups = [c for c in run.calls if c[:2] == ["gh", "api"]]
    expect_equal(len(lookups), 1)
    expect("--milestone" in creates(run)[0], "the claim carries the milestone")


@pytest.mark.parametrize(
    ("canned", "why"),
    [
        (Canned(gh_titles="nightly\n"), "no open semantic version milestone"),
        (Canned(gh_titles=""), "no open semantic version milestone"),
    ],
)
def test_no_semver_milestone_creates_the_issue_without_one_and_says_so(
    tmp_path: Path, canned: Canned, why: str
) -> None:
    write_baseline(tmp_path)
    run = StubRun(canned)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--file-issues", run=run), 0)
    (create,) = creates(run)
    expect("--milestone" not in create, "no milestone flag without a title")
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "filed")
    note = read_report(tmp_path)["notes"][0]
    expect(note.startswith("issues were created without a milestone") and why in note, note)
    expect(f"Note: {note}" in read_markdown(tmp_path), "report.md carries the note")


class MilestoneApiFails(StubRun):
    """Only the milestone lookup fails."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, failing `gh api`.

        Returns:
            The StubRun result, or a failed lookup.
        """
        command = list(argv)
        if command[:2] == ["gh", "api"]:
            self._log.append((command, timeout_s))
            return mwv.RunResult(1, "", "HTTP 403")
        return super().__call__(argv, timeout_s)


def test_a_failed_lookup_does_not_lose_the_detection(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = MilestoneApiFails()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--file-issues", run=run), 0)
    (create,) = creates(run)
    expect("--milestone" not in create, "no milestone flag after a failed lookup")
    note = read_report(tmp_path)["notes"][0]
    expect("lookup failed: HTTP 403" in note, note)
