"""Tests for model_watch.py numbers: an integer too large for a float is a missing metric."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.eval.model_watch_helpers import (
    Canned,
    StubRun,
    catalog,
    mwv,
    registry_dict,
    rows_of,
    run_main,
    write_baseline,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

HUGE = "9" * 400
ONE = catalog(**{"claude-opus-5-6": "2026-12-21"})


def test_metric_at_treats_an_integer_too_large_for_a_float_as_missing() -> None:
    data = json.loads(f'{{"a": {{"b": {HUGE}}}}}')
    expect_equal(mwv.metric_at(data, "a.b"), None)
    expect_equal(mwv.metric_at({"a": {"b": 2}}, "a.b"), 2.0)


def test_a_huge_integer_in_the_baseline_fails_the_row(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    path = tmp_path / "evals" / "alpha" / "baseline.json"
    path.write_text(f'{{"aggregate": {{"caught": {{"rate": {HUGE}}}}}}}', encoding="utf-8")
    expect_equal(run_main(tmp_path, registry_dict(), ONE, run=StubRun()), 1)
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "FAILED")
    expect("baseline lacks metrics" in row["reason"], row["reason"])


def test_a_huge_integer_in_the_live_result_fails_the_row(tmp_path: Path) -> None:
    write_baseline(tmp_path)
    live = f'{{"aggregate": {{"caught": {{"rate": {HUGE}}}}}}}'
    run = StubRun(Canned(live_json=live))
    expect_equal(run_main(tmp_path, registry_dict(), ONE, "--live", run=run), 1)
    row = rows_of(tmp_path)[0]
    expect_equal(row["status"], "FAILED")
    expect("missing in the new result" in row["reason"], row["reason"])
