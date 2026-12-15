"""Tests for `slot_problems`: a frozen report or replication refuses rows outside the slots.

A row with a rep above the registered count, a fixture that is not scored, or an arm
that the harness does not have would be scored as a slot of its own. The tokens and the
acceptance of that row would enter the totals of its track.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_replicate, wv_report
from evals.workflow_value.wv_slot_check import slot_problems
from tests.evals.workflow_value_replicate_support import (
    DATE,
    FREEZE,
    FREEZE_2,
    RUN1_ROWS,
    frozen_protocol,
    with_frozen,
)
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc

REFUSED = 2


def _rows() -> list[Doc]:
    lines = RUN1_ROWS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _stray(change: Doc) -> Doc:
    return {**_rows()[0], **change}


def _write(folder: Path, name: str, rows: list[Doc]) -> Path:
    path = folder / name
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    return path


def _protocol(folder: Path, cfg: Doc) -> Path:
    path = folder / "protocol.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def _report(folder: Path, rows: list[Doc], cfg: Doc, *extra: str) -> int:
    argv = list(extra)
    argv += ["--rows", str(_write(folder, "rows.jsonl", rows))]
    argv += ["--protocol", str(_protocol(folder, cfg)), "--out", str(folder / "out")]
    return wv_report.main([*argv, "--freeze-commit", FREEZE, "--date", DATE])


def _errors(capsys: pytest.CaptureFixture[str]) -> str:
    return capsys.readouterr().err


@pytest.mark.parametrize(
    ("change", "kind", "name"),
    [
        ({"rep": 999}, "rep", "999"),
        ({"fixture": "duration"}, "fixture", "'duration'"),
        ({"arm": "no-such-arm"}, "arm", "'no-such-arm'"),
    ],
)
def test_report_refuses_a_row_outside_the_registered_slots(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], change: Doc, kind: str, name: str
) -> None:
    verify_equal(_report(tmp_path, [*_rows(), _stray(change)], frozen_protocol()), REFUSED)
    err = _errors(capsys)
    verify(err.startswith("error: run 'this report': 1 slots with a "), err)
    verify(f"a {kind} outside" in err and name in err, err)
    verify(not (tmp_path / "out").exists(), "no report for rows outside the slots")


def test_report_refuses_an_arm_that_the_harness_does_not_have(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = frozen_protocol()
    cfg["harnesses"]["codex"]["arms"] = [a for a in cfg["harnesses"]["codex"]["arms"] if a != "aa"]
    verify_equal(_report(tmp_path, _rows(), with_frozen(cfg)), REFUSED)
    err = _errors(capsys)
    verify("a combination outside" in err and "('codex', 'aa'," in err, err)
    verify(not (tmp_path / "out").exists())


def test_slot_problems_lists_five_names_and_the_count() -> None:
    cfg, tasks = frozen_protocol(), registered("tasks.json")
    rows = [*_rows(), *[_stray({"rep": 100 + n}) for n in range(8)]]
    (line,) = slot_problems("r", rows, cfg, tasks)
    verify(line.startswith("run 'r': 8 slots with a rep outside"), line)
    verify_equal(line.count("("), 5)


def test_report_accepts_the_registered_rows(tmp_path: Path) -> None:
    verify_equal(_report(tmp_path, _rows(), frozen_protocol()), 0)
    verify((tmp_path / "out" / "report.md").is_file())


def test_a_draft_protocol_with_pilot_rows_is_not_checked(tmp_path: Path) -> None:
    draft = {k: v for k, v in frozen_protocol().items() if k != "frozen"} | {"status": "draft"}
    pilot = [_stray({"fixture": "duration"})]
    verify_equal(slot_problems("r", pilot, draft, registered("tasks.json")), [])
    verify_equal(
        _report(tmp_path, [*_rows(), _stray({"fixture": "duration"})], draft, "--no-splits"), 0
    )


def test_replicate_names_the_label_of_the_run_with_the_bad_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = _write(tmp_path, "good.jsonl", _rows())
    bad = _write(tmp_path, "bad.jsonl", [*_rows(), _stray({"rep": 999})])
    protocol = _protocol(tmp_path, frozen_protocol())
    argv = [
        "--run",
        f"run 1|{good}|{protocol}|{FREEZE}",
        "--run",
        f"run 2|{bad}|{protocol}|{FREEZE_2}",
    ]
    argv += ["--record", "run 2", "--date", DATE, "--out", str(tmp_path / "x.md")]
    verify_equal(wv_replicate.main(argv), REFUSED)
    err = _errors(capsys)
    verify(err.startswith("error: run 'run 2': 1 slots with a rep outside"), err)
    verify("999" in err, err)
    verify(not (tmp_path / "x.md").exists())
