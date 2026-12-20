"""Tests for `model_problems` of evals/workflow_value/wv_report_inputs.py.

`wv_report` and `wv_replicate` refuse rows whose `requested_model` is not the model that
the protocol registers for the harness of the row. The check applies to a draft protocol
and to a frozen protocol.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_replicate, wv_report
from evals.workflow_value.wv_report_inputs import model_problems
from tests.evals.workflow_value_replicate_support import (
    DATE,
    FREEZE,
    RUN1_ROWS,
    frozen_protocol,
    run_argv,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

REFUSED = 2


def _rows_of(model: str | None, folder: Path) -> Path:
    """Copy the rows of run 1 with the `requested_model` of every codex row replaced.

    Returns:
        The path of the new rows file. A `None` model removes the field.
    """
    out = []
    for line in RUN1_ROWS.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["harness"] == "codex":
            row.pop("requested_model", None)
            if model:
                row["requested_model"] = model
        out.append(json.dumps(row))
    path = folder / "other-rows.jsonl"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def test_model_problems_accepts_the_rows_of_run_1() -> None:
    rows = [json.loads(x) for x in RUN1_ROWS.read_text(encoding="utf-8").splitlines()]
    verify_equal(model_problems("r1", rows, frozen_protocol()), [])


@pytest.mark.parametrize("model", ["another-model", None])
def test_model_problems_names_the_harness_the_count_and_both_models(
    tmp_path: Path, model: str | None
) -> None:
    rows = [json.loads(x) for x in _rows_of(model, tmp_path).read_text("utf-8").splitlines()]
    found = model_problems("r1", rows, frozen_protocol())
    count = sum(1 for r in rows if r["harness"] == "codex")
    verify_equal(len(found), 1)
    verify(f"{count} codex rows" in found[0] and "gpt-6.2-sol" in found[0], found[0])
    verify((model or "none") in found[0] and "r1" in found[0], found[0])


def test_model_problems_applies_to_a_draft_protocol_too(tmp_path: Path) -> None:
    rows = [
        json.loads(x) for x in _rows_of("another-model", tmp_path).read_text("utf-8").splitlines()
    ]
    draft = {**frozen_protocol(), "status": "draft"}
    verify_equal(len(model_problems("r1", rows, draft)), 1)


def test_report_refuses_rows_of_another_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps(frozen_protocol()), encoding="utf-8")
    rows = str(_rows_of("another-model", tmp_path))
    argv = ["--rows", rows, "--protocol", str(protocol), "--out", str(tmp_path / "out")]
    argv += ["--freeze-commit", FREEZE, "--date", DATE]
    verify_equal(wv_report.main(argv), REFUSED)
    verify("requested_model another-model" in capsys.readouterr().err)
    verify(not (tmp_path / "out").exists(), "no report for rows of another model")


def test_replicate_refuses_rows_of_another_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = str(_rows_of("another-model", tmp_path))
    argv = [
        x.replace(str(RUN1_ROWS), other)
        for x in run_argv(tmp_path, frozen_protocol(), tmp_path / "x.md")
    ]
    verify_equal(wv_replicate.main(argv), REFUSED)
    verify("requested_model another-model" in capsys.readouterr().err)
    verify(not (tmp_path / "x.md").exists(), "no file for rows of another model")
