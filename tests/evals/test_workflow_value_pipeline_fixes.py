"""Tests for the pipeline fixes of the review round: judge faults and atomic writes.

They cover `wv_pipeline`, `wv_records`, and the spread report. No test starts a model.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_calibrate, wv_fixture, wv_judge, wv_records
from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value.forge.gh_stub_store import atomic_write
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc

from tests.evals.workflow_value_pipeline_support import (
    FAULT,
    GOOD,
    MODEL,
    NO_DELIVERABLE,
    TRACKS,
    _put,
    _scored,
)

# E1: a stored judge fault is judged again.


def test_run_judge_judges_a_stored_fault_again_and_leaves_final_results_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    _put(runs, "a", _scored("a"), FAULT)
    _put(runs, "b", _scored("b"), NO_DELIVERABLE)
    _put(runs, "c", _scored("c"), GOOD)
    _put(runs, "d", _scored("d", void="foreign model"), FAULT)
    _put(runs, "e", _scored("e"))
    seen: list[str] = []

    def fake(folder: Path, _record: Doc, _tasks: Doc, _cfg: Doc) -> Doc:
        seen.append(folder.name)
        wv_records.write_json(folder / "judge.json", GOOD)
        return GOOD

    monkeypatch.setattr(pipe, "judge_one", fake)
    verify_equal(pipe.run_judge(runs, TRACKS, {}, 1), 0)
    verify_equal(sorted(seen), ["a", "e"])


def test_run_judge_counts_every_fault_left_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    _put(runs, "a", _scored("a"), FAULT)
    _put(runs, "b", _scored("b"), NO_DELIVERABLE)
    _put(runs, "c", _scored("c"), GOOD)
    _put(runs, "d", _scored("d"))

    def fake(folder: Path, _record: Doc, _tasks: Doc, _cfg: Doc) -> Doc:
        wv_records.write_json(folder / "judge.json", FAULT)
        return FAULT

    monkeypatch.setattr(pipe, "judge_one", fake)
    verify_equal(pipe.run_judge(runs, TRACKS, {}, 1), 2)


def test_calibrate_judges_a_stored_fault_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tasks: Doc = {
        "pilot_fixtures": [],
        "scored_fixtures": ["a"],
        "tracks": {"t": {"deliverable": "ONE.md", "rubric": [{"id": "r1", "text": "x"}]}},
    }
    monkeypatch.setattr(
        wv_fixture, "load", lambda name: {"name": name, "reference": {"ONE.md": ["one"]}}
    )
    monkeypatch.setattr(wv_fixture, "tree", lambda _fixture, _stage: {})
    monkeypatch.setattr(wv_judge, "build_prompt", lambda *_args: "prompt")
    seen: list[str] = []

    def fake(folder: Path, record: Doc, _tasks: Doc, _cfg: Doc) -> Doc:
        seen.append(record["run_id"])
        result = {"items": {"r1": record["kind"] == "ref"}, "fault": "", "attempts": 1}
        wv_records.write_json(folder / "judge.json", result)
        return result

    monkeypatch.setattr(pipe, "judge_one", fake)
    _put(tmp_path, "a-t-ref", None, FAULT)
    swap = next(c for c in pipe.calibration_cases(tasks, ["a"]) if c["kind"] == "swap")
    digest = wv_calibrate.judged_digest(swap, tasks, {})
    _put(tmp_path, "a-t-swap", None, GOOD | {"items": {"r1": False}, "digest": digest})
    verify_equal(pipe.calibrate(tmp_path, tasks, {}, 1), [])
    verify_equal(seen, ["a-t-ref"])


# E2: atomic writes and record loading.


def test_write_json_keeps_the_old_file_when_the_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "judge.json"
    path.write_text("old", encoding="utf-8")

    def refuse(_self: Path, _target: Path) -> Path:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(OSError, match="disk full"):
        wv_records.write_json(path, {"new": 1})
    verify_equal(path.read_text(encoding="utf-8"), "old")


def test_confirm_models_and_judge_one_write_through_the_atomic_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written: list[str] = []
    real = atomic_write

    def spy(path: Path, text: str) -> None:
        written.append(path.name)
        real(path, text)

    monkeypatch.setattr(wv_records, "atomic_write", spy)
    runs = tmp_path / "runs"
    folder = _put(runs, "a", _scored("a"))
    pipe.confirm_models(runs, {"s-a": [MODEL]})
    wv_records.write_json(folder / "judge.json", GOOD)
    verify_equal(written, ["record.json", "judge.json"])
    verify_equal(sorted(p.name for p in folder.iterdir()), ["judge.json", "record.json"])


def test_load_records_names_the_file_of_a_record_that_is_not_json(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    folder = _put(runs, "a", None)
    (folder / "record.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(HarnessError, match=re.escape(str(folder / "record.json"))):
        wv_records.load_records(runs)


def test_load_records_skips_a_folder_with_no_record(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    _put(runs, "a", None, GOOD)
    _put(runs, "b", _scored("b"))
    verify_equal([folder.name for folder, _ in wv_records.load_records(runs)], ["b"])
