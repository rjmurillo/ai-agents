"""Tests for `failure_site` and the plan checks that come before the empty-plan check.

A failure record named only `type: message`, so a reader could not find the line that raised.
`wv_run.main` printed "the filters select no slot" for `--reps -1`, which hid the real error.
"""

from __future__ import annotations

import json
import string
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_attempts, wv_run
from tests.evals.test_workflow_value_run_plan_errors import _argv
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import pytest


def _raise_in_harness() -> None:
    wv_attempts.next_attempt("x", Path("/nonexistent/wv-out"))


def test_failure_site_names_the_innermost_harness_frame() -> None:
    try:
        _raise_in_harness()
    except OSError as exc:
        site = wv_attempts.failure_site(exc)
    verify(site is not None and site.startswith("evals/workflow_value/wv_attempts.py:"), str(site))


def test_failure_site_holds_no_absolute_or_home_path() -> None:
    try:
        _raise_in_harness()
    except OSError as exc:
        site = wv_attempts.failure_site(exc) or ""
    verify(not site.startswith("/") and str(Path.home()) not in site, site)
    verify(len(site) <= wv_attempts.SITE_LIMIT, site)


def test_failure_site_is_none_without_a_harness_frame() -> None:
    try:
        json.loads("{")
    except ValueError as exc:
        verify_equal(wv_attempts.failure_site(exc), None)
    verify_equal(wv_attempts.failure_site(ValueError("never raised")), None)


def test_the_failure_record_carries_the_site_and_keeps_the_void_text() -> None:
    try:
        _raise_in_harness()
    except OSError as exc:
        record = wv_attempts.failure_record({"run_id": "r"}, exc)
    verify(record["void"].startswith("setup failed: FileNotFoundError: "), record["void"])
    verify(record["failure_site"].startswith("evals/workflow_value/"), str(record))


def test_a_record_without_a_harness_frame_has_no_site_field() -> None:
    record = wv_attempts.failure_record({"run_id": "r"}, ValueError("x"))
    verify("failure_site" not in record, str(record))


def test_the_written_failure_record_holds_the_site(tmp_path: Path) -> None:
    try:
        _raise_in_harness()
    except OSError as exc:
        wv_attempts.failure(tmp_path / "f", {"run_id": "r"}, exc)
    saved = json.loads((tmp_path / "f" / "record.json").read_text(encoding="utf-8"))
    verify(saved["failure_site"].endswith(tuple(string.digits)), str(saved))


def test_a_negative_rep_count_names_the_rep_error_not_the_empty_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = wv_run.main(_argv(tmp_path / "out", reps=["-1"]))
    err = capsys.readouterr().err
    verify_equal(code, 2)
    verify("--reps -1: the number of reps must be 1 or more" in err, err)
    verify("select no slot" not in err, err)


def test_an_empty_plan_without_a_plan_error_still_names_the_filters(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = wv_run.main(_argv(tmp_path / "out", harness=["codex"], arms=["lean"]))
    verify_equal(code, 2)
    verify("the filters select no slot" in capsys.readouterr().err)
