"""Tests for model_watch.py claim-before-spend, the live slot, and mid-loop failure reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    DEFAULT_ANSWERS,
    ISSUE_URL,
    Canned,
    StubRun,
    catalog,
    mw,
    mwr,
    read_markdown,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
    write_registry,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence

    from model_watch_registry import RunResult

OLD = "claude-opus-5-6"
NEW_ID = "claude-sonnet-5-6"
TWO = catalog(**{OLD: "2026-12-20", NEW_ID: "2026-12-21"})
ONE = catalog(**{OLD: "2026-12-21"})
LIVE = ("--live", "--file-issues")


def kinds(run: StubRun, *words: str) -> list[list[str]]:
    return [call for call in run.calls if call[:3] == ["gh", *words]]


def is_live(call: list[str]) -> bool:
    return "--output" in call


class RecordingRun(StubRun):
    """Keep what each issue body file held at the moment of the gh call, and fail on request."""

    def __init__(
        self,
        canned: Canned = DEFAULT_ANSWERS,
        *,
        fail: str = "",
        environ: dict[str, str] | None = None,
    ) -> None:
        """Bind the canned answers and the gh subcommand (`create` or `edit`) to fail."""
        super().__init__(canned, environ)
        self.fail = fail
        self.bodies: list[tuple[str, str]] = []

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, recording bodies and failing the chosen subcommand.

        Returns:
            The StubRun result, or a failed result for the chosen subcommand.
        """
        command = list(argv)
        if command[:2] == ["gh", "issue"] and command[2] in {"create", "edit"}:
            body = Path(command[command.index("--body-file") + 1]).read_text(encoding="utf-8")
            self.bodies.append((command[2], body))
            if command[2] == self.fail:
                self._log.append((command, timeout_s))
                return mwr.RunResult(1, "", "HTTP 500")
        return super().__call__(argv, timeout_s)


class DryFailsFor(StubRun):
    """The free dry run fails for one model."""

    def __init__(self, model: str) -> None:
        """Name the model whose dry run fails."""
        super().__init__()
        self.model = model

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, failing the dry run of the chosen model.

        Returns:
            The StubRun result, or a failed dry run.
        """
        command = list(argv)
        if "--dry-run" in command and self.model in command:
            self._log.append((command, timeout_s))
            return mwr.RunResult(2, "", "ERROR: corpus ref missing")
        return super().__call__(argv, timeout_s)


def test_happy_path_claims_before_spend_then_edits_once(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    expect_equal(len(kinds(run, "issue", "create")), 1)
    edits = kinds(run, "issue", "edit")
    expect_equal(len(edits), 1)
    expect_equal(edits[0][3], ISSUE_URL)
    marks = [c for c in run.calls if is_live(c) or c[:3] == ["gh", "issue", "create"]]
    expect_equal([is_live(c) for c in marks], [False, True])
    (_, claim), (_, final) = run.bodies
    expect("started at" in claim and "in progress" in claim, f"claim body: {claim!r}")
    expect("RAN" in final and "in progress" not in final, "the edit carries the final report")
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "filed")


def test_claim_create_failure_spends_nothing_and_raises(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(fail="create")
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 3)
    expect_equal([c for c in run.calls if is_live(c)], [])
    expect("HTTP 500" in read_report(tmp_path)["error"], "the cause is in the report")


def test_edit_failure_after_paid_work_is_claimed_and_exits_three(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(fail="edit")
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *LIVE, run=run), 3)
    models = read_report(tmp_path)["new_models"]
    expect_equal([m["model"] for m in models], [OLD, NEW_ID])
    first = models[0]
    expect_equal(first["issue"], "claimed")
    expect("HTTP 500" in first["issue_error"], "the per-model error is recorded")
    expect_equal(rows_of(tmp_path, 1)[0]["status"], "DEFERRED")
    markdown = read_markdown(tmp_path)
    expect("Issue update failed: `" in markdown, "report.md code-spans the error")
    expect("error" not in read_report(tmp_path), "the run itself did not stop")
    second = StubRun(Canned(gh_list=json.dumps([{"title": f"Model release benchmarks: {OLD}"}])))
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=second), 0)
    expect_equal([c for c in second.calls if is_live(c)], [])


def test_a_smoke_run_files_nothing(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, "--smoke", run=run), 0)
    expect_equal(kinds(run, "issue", "create") + kinds(run, "issue", "edit"), [])
    expect_equal(read_report(tmp_path)["new_models"][0]["issue"], "none")


def test_a_free_failing_model_leaves_the_live_slot_to_the_next(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = DryFailsFor(OLD)
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *LIVE, run=run), 1)
    models = read_report(tmp_path)["new_models"]
    expect_equal([m["corpora"][0]["status"] for m in models], ["FAILED", "RAN"])
    expect_equal([m["issue"] for m in models], ["none", "filed"])
    expect_equal(len(kinds(run, "issue", "create")), 1)


def test_two_healthy_models_use_one_slot(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = StubRun()
    expect_equal(run_main(tmp_path, registry_dict(), TWO, *LIVE, run=run), 0)
    expect_equal([rows_of(tmp_path, i)[0]["status"] for i in range(2)], ["RAN", "DEFERRED"])
    expect_equal(len([c for c in run.calls if is_live(c)]), 1)


class GhFailsOnCreate(StubRun):
    """Every `gh issue create` fails, as a gh outage in the middle of the loop would."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, except for a failed create.

        Returns:
            The StubRun result, or a failed create.
        """
        command = list(argv)
        if command[:3] == ["gh", "issue", "create"]:
            self._log.append((command, timeout_s))
            return mwr.RunResult(1, "", "HTTP 502")
        return super().__call__(argv, timeout_s)


def test_a_watch_error_inside_the_loop_is_reported(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    expect_equal(
        run_main(tmp_path, registry_dict(), TWO, "--file-issues", run=GhFailsOnCreate()), 3
    )
    expect("HTTP 502" in read_report(tmp_path)["error"], "report.json has the error")
    markdown = read_markdown(tmp_path)
    expect("Run stopped: `" in markdown, "report.md has the stop line")


class Boom(StubRun):
    """The runner raises something that is not a WatchError."""

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Raise on the first dry run.

        Raises:
            RuntimeError: Always.
        """
        self._log.append((list(argv), timeout_s))
        msg = "kaboom"
        raise RuntimeError(msg)


def test_a_non_watch_error_inside_the_loop_is_reported_then_raised(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    reg = write_registry(tmp_path, registry_dict())
    cat = tmp_path / "catalog.json"
    cat.write_text(json.dumps(ONE), encoding="utf-8")
    argv = ["--registry", str(reg), "check", "--catalog", str(cat), "--root", str(tmp_path)]
    argv += ["--out-dir", str(tmp_path / "out")]
    with pytest.raises(RuntimeError, match="kaboom"):
        mw.main(argv, Boom(), None, {})
    expect_equal(read_report(tmp_path)["error"], "kaboom")
    expect("Run stopped: `kaboom`" in read_markdown(tmp_path), "report.md has the stop line")
