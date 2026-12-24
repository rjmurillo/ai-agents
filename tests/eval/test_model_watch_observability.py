"""Tests for model_watch.py progress lines, the run link, and the job summary append."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_fakes import FakeClock
from tests.eval.model_watch_helpers import (
    STUB_KEY,
    Canned,
    StubRun,
    catalog,
    corpus_entry,
    is_live,
    mwrep,
    read_markdown,
    read_report,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.eval.model_watch_recorders import LiveBoom, RecordingRun
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from model_watch_values import RunResult

OLD = "claude-opus-5-6"
ONE = catalog(**{OLD: "2026-12-21"})
LIVE = ("--live", "--file-issues")
RUN_ENV = {
    "GITHUB_SERVER_URL": "https://github.test",
    "GITHUB_REPOSITORY": "o/r",
    "GITHUB_RUN_ID": "991",
}
RUN_URL = "https://github.test/o/r/actions/runs/991"
TWO_CORPORA = registry_dict([corpus_entry("alpha"), corpus_entry("beta")])


def test_one_progress_line_per_finished_row_without_secrets(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path, "alpha")
    write_baseline(tmp_path, "beta")
    run = RecordingRun(Canned(live_rc=2, live_err=f"boom {STUB_KEY}"))
    run_main(tmp_path, TWO_CORPORA, ONE, "--live", run=run)
    lines = [x for x in capsys.readouterr().err.splitlines() if x.startswith("model-watch:")]
    expect_equal(len(lines), 2)
    expect(lines[0].startswith(f"model-watch: {OLD} alpha FAILED: live run exit 2"), lines[0])
    expect(lines[1].startswith(f"model-watch: {OLD} beta FAILED"), lines[1])
    expect(all("took " in line for line in lines), f"elapsed shown: {lines}")
    expect(STUB_KEY not in "\n".join(lines), "the secret never reaches a progress line")


def test_a_live_row_records_elapsed_seconds_and_a_dry_row_does_not(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run_main(tmp_path, registry_dict(), ONE, "--live", run=RecordingRun())
    expect(isinstance(rows_of(tmp_path)[0]["elapsed_s"], int), "live row has elapsed_s")
    run_main(tmp_path, registry_dict(), ONE, run=RecordingRun())
    expect("elapsed_s" not in rows_of(tmp_path)[0], "a row that never ran live has none")


def test_the_run_url_reaches_every_body_and_the_report_when_set(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(environ=RUN_ENV)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    for verb, body in run.bodies:
        expect(RUN_URL in body, f"{verb} body links the run: {body!r}")
    expect_equal(read_report(tmp_path)["run_url"], RUN_URL)
    expect(f"Run: {RUN_URL}" in read_markdown(tmp_path), "report.md links the run")


def test_the_run_url_reaches_the_stop_and_the_finished_notices(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    boom = LiveBoom(environ=RUN_ENV)
    with pytest.raises(RuntimeError, match="kaboom"):
        run_main(tmp_path, registry_dict(), ONE, *LIVE, run=boom)
    expect("stopped" in boom.bodies[-1][1] and RUN_URL in boom.bodies[-1][1], "stop notice")
    failed = RecordingRun(fail="edit", environ=RUN_ENV)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=failed), 3)
    notice = failed.bodies[-1][1]
    expect("Do not re-run" in notice and RUN_URL in notice, f"finished notice: {notice!r}")


@pytest.mark.parametrize("missing", sorted(RUN_ENV))
def test_the_run_url_is_omitted_when_any_part_is_unset(tmp_path: Path, missing: str) -> None:
    write_baseline(tmp_path)
    environ = {k: v for k, v in RUN_ENV.items() if k != missing}
    run = RecordingRun(environ=environ)
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    for _, body in run.bodies:
        expect("Workflow run" not in body, f"no dangling link: {body!r}")
    expect("run_url" not in read_report(tmp_path), "report.json has no run_url")
    expect("Run: " not in read_markdown(tmp_path), "report.md has no run line")


def test_a_failing_summary_append_is_logged_and_does_not_fail_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path)
    run = RecordingRun(environ={mwrep.SUMMARY_ENV: str(tmp_path)})
    expect_equal(run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run), 0)
    expect("job summary append failed" in capsys.readouterr().err, "the failure is logged")
    expect((tmp_path / "out" / "report.json").exists(), "report.json is still written")


def test_a_failing_summary_append_does_not_replace_the_original_exception(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_baseline(tmp_path)
    run = LiveBoom(environ={mwrep.SUMMARY_ENV: str(tmp_path)})
    with pytest.raises(RuntimeError, match="kaboom"):
        run_main(tmp_path, registry_dict(), ONE, *LIVE, run=run)
    expect("job summary append failed" in capsys.readouterr().err, "the failure is logged")


class TickingRun(StubRun):
    """Advance a fake clock by `step` seconds on each live run."""

    def __init__(self, canned: Canned, clock: FakeClock, step: int) -> None:
        """Bind the canned answers, the clock, and the seconds one live run takes."""
        super().__init__(canned)
        self._clock = clock
        self._step = step

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun; a live run first moves the clock.

        Returns:
            The StubRun result.
        """
        if is_live(list(argv)):
            self._clock.advance(self._step)
        return super().__call__(argv, timeout_s)


@pytest.mark.parametrize(("canned", "status"), [(Canned(), "RAN"), (Canned(live_rc=2), "FAILED")])
def test_elapsed_comes_from_the_injected_clock(tmp_path: Path, canned: Canned, status: str) -> None:
    write_baseline(tmp_path)
    clock = FakeClock()
    run = TickingRun(canned, clock, 42)
    run_main(tmp_path, registry_dict(), ONE, "--live", run=run, clock=clock)
    row = rows_of(tmp_path)[0]
    expect_equal((row["status"], row["elapsed_s"]), (status, 42))
