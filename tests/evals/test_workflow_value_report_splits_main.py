"""Tests for `main` of evals/workflow_value/wv_report.py with the registered splits.

The report builder reads the splits, checks them, and writes both sections.
"""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_report,
    wv_report_cells,
    wv_report_cost,
    wv_score,
)
from tests.evals.workflow_value_report_splits_support import CFG, SPLITS, _rows
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from evals.workflow_value.wv_types import Doc


def _write_inputs(folder: Path, splits: Doc) -> list[str]:
    rows = folder / "runs.jsonl"
    rows.write_text("".join(json.dumps(row) + "\n" for row in _rows()), encoding="utf-8")
    (folder / "protocol.json").write_text(json.dumps(CFG), encoding="utf-8")
    (folder / "splits.json").write_text(json.dumps(splits), encoding="utf-8")
    names = ("rows", "protocol", "splits", "out")
    files = ("runs.jsonl", "protocol.json", "splits.json", "out")
    return [
        part
        for name, file in zip(names, files, strict=True)
        for part in (f"--{name}", str(folder / file))
    ]


def test_main_writes_the_report_with_both_splits(tmp_path: Path) -> None:
    verify_equal(wv_report.main(_write_inputs(tmp_path, SPLITS)), 0)
    text = (tmp_path / "out" / "splits.md").read_text(encoding="utf-8")
    verify("## Verdict per task tag" in text, text)
    verify("## Corrections by type, per arm" in text, text)


def test_main_refuses_splits_that_do_not_fit_the_task_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    splits = copy.deepcopy(SPLITS)
    del splits["task_tags"]["review-pr/csvmerge"]
    refused = 2
    verify_equal(wv_report.main(_write_inputs(tmp_path, splits)), refused)
    verify(not (tmp_path / "out").exists(), "no report for unfit splits")
    err = capsys.readouterr().err
    verify("splits.json does not fit:" in err, err)
    verify("task tags differ from the scored tasks: ['review-pr/csvmerge']" in err, err)
    verify("review-pr/csvmerge: the rows hold this task, and it has no tag" in err, err)


def test_main_refuses_rows_of_a_task_with_no_tag_unless_splits_are_off(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = _write_inputs(tmp_path, SPLITS)
    rows = [{**row, "fixture": "duration"} for row in _rows()]
    (tmp_path / "runs.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    refused = 2
    verify_equal(wv_report.main(argv), refused)
    verify("babysit-pr/duration: the rows hold this task" in capsys.readouterr().err, "no reason")
    verify_equal(wv_report.main([*argv, "--no-splits"]), 0)
    text = (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    verify("## Verdict per task tag" not in text, text)


def test_track_table_labels_a_non_base_arm_without_a_base_cell_no_base() -> None:
    costs = {
        ("claude", "toolkit", "t1"): wv_score.TrackCost(1, 1, 500, 500, 0, 0.4, 0, 0, 0.0),
        ("claude", "base", "t2"): wv_score.TrackCost(1, 1, 1000, 1000, 0, 1.0, 0, 0, 0.0),
    }
    harnesses = {"claude": ["base", "toolkit"]}
    cells = wv_report_cells.cells_of(
        costs, harnesses, wv_score.Band(0.8, 1.25), wv_report_cells.Scope(["t1", "t2"])
    )
    lines = wv_report_cost.track_table(cells, "claude", ["base", "toolkit"]).splitlines()[2:]
    data = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines]
    verify_equal([row[:2] for row in data], [["t1", "toolkit"], ["t2", "base"]])
    verify_equal(data[0][5:7], ["n/a", "no base"])
    verify_equal(data[1][5:7], ["1.000", "baseline"])
