"""Tests for the pipeline fixes of the review round: judge faults, atomic writes, void causes.

They cover `wv_pipeline`, `wv_records`, and the spread report. No test starts a model.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture, wv_records, wv_resample
from evals.workflow_value import wv_judge as judge
from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value.forge.gh_stub_store import atomic_write
from evals.workflow_value.wv_types import HarnessError
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

MODEL = "claude-sonnet-5-5"
CODEX = "gpt-5.5"

# E1: a stored judge fault is judged again.

TRACKS: Doc = {"tracks": {"t": {"rubric": [{"id": "i1"}]}}}
GOOD: Doc = {"items": {"i1": True}, "fault": "", "attempts": 1, "notes": ""}
FAULT: Doc = {"items": None, "fault": "judge call timed out", "attempts": 3, "notes": ""}
NO_DELIVERABLE: Doc = {"items": None, "fault": judge.NO_DELIVERABLE, "attempts": 0, "notes": ""}


def _put(runs: Path, name: str, record: Doc | None, stored: Doc | None = None) -> Path:
    folder = runs / name
    folder.mkdir(parents=True)
    if record is not None:
        (folder / "record.json").write_text(json.dumps(record), encoding="utf-8")
    if stored is not None:
        (folder / "judge.json").write_text(json.dumps(stored), encoding="utf-8")
    return folder


def _scored(run_id: str, **over: Json) -> Doc:
    base: Doc = {
        "run_id": run_id,
        "harness": "claude",
        "arm": "base",
        "fixture": "f",
        "track": "t",
        "rep": 1,
        "attempt": 1,
        "void": None,
        "requested_model": MODEL,
        "checks": {"c": True},
        "facts": {"session": f"s-{run_id}", "served_models": [MODEL], "error": None},
        "observation": {"deliverable": "text"},
    }
    return {**base, **over}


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
    seen: list[str] = []

    def fake(folder: Path, record: Doc, _tasks: Doc, _cfg: Doc) -> Doc:
        seen.append(record["run_id"])
        result = {"items": {"r1": record["kind"] == "ref"}, "fault": "", "attempts": 1}
        wv_records.write_json(folder / "judge.json", result)
        return result

    monkeypatch.setattr(pipe, "judge_one", fake)
    _put(tmp_path, "a-t-ref", None, FAULT)
    _put(tmp_path, "a-t-swap", None, GOOD | {"items": {"r1": False}})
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


# E3: confirm_models applies R-VOID causes 4, 5, and 6.


def _confirm(tmp_path: Path, record: Doc, entry: Json) -> tuple[list[str], Doc]:
    runs = tmp_path / "runs"
    _put(runs, "r", record)
    changed = pipe.confirm_models(runs, {"s-r": entry} if entry is not None else {})
    return changed, json.loads((runs / "r" / "record.json").read_text(encoding="utf-8"))


def test_models_are_compared_as_sets(tmp_path: Path) -> None:
    changed, got = _confirm(tmp_path / "a", _scored("r"), {"models": [MODEL, MODEL]})
    verify_equal((changed, got["void"]), ([], None))
    changed, got = _confirm(tmp_path / "b", _scored("r"), [MODEL, "gpt-5"])
    verify_equal(changed, ["r"])
    verify(got["void"].startswith("foreign model"))


def test_a_foreign_model_in_the_stream_voids_a_claude_attempt_with_no_log_row(
    tmp_path: Path,
) -> None:
    record = _scored("r")
    record["facts"]["served_models"] = [MODEL, "other-model"]
    changed, got = _confirm(tmp_path, record, None)
    verify_equal((changed, got["void"]), (["r"], f"foreign model: {[MODEL, 'other-model']}"))


def test_an_error_with_failed_provider_requests_is_a_provider_error(tmp_path: Path) -> None:
    record = _scored("r")
    record["facts"]["error"] = "error_during_execution"
    changed, got = _confirm(tmp_path, record, {"models": [MODEL], "errors": 2, "efforts": ["high"]})
    verify_equal((changed, got["void"]), (["r"], "provider error: 2 failed requests"))
    verify_equal((got["provider_errors"], got["provider_efforts"]), (2, ["high"]))


@pytest.mark.parametrize(
    ("error", "errors"),
    [("error_during_execution", 0), (None, 3), ("error_during_execution", None)],
)
def test_an_error_alone_or_failed_requests_alone_is_scored(
    tmp_path: Path, error: str | None, errors: int | None
) -> None:
    record = _scored("r")
    record["facts"]["error"] = error
    entry: Doc = {"models": [MODEL]}
    if errors is not None:
        entry["errors"] = errors
    changed, got = _confirm(tmp_path, record, entry)
    verify_equal((changed, got["void"]), ([], None))
    verify_equal((got["provider_errors"], got["provider_efforts"]), (errors or 0, []))


def test_a_codex_attempt_with_no_row_is_void_unless_it_timed_out(tmp_path: Path) -> None:
    codex = {"harness": "codex", "requested_model": CODEX}
    changed, got = _confirm(tmp_path / "a", _scored("r", **codex), None)
    verify_equal((changed, got["void"]), (["r"], "served model not confirmed by the provider log"))
    changed, got = _confirm(tmp_path / "b", _scored("r", timed_out=True, **codex), None)
    verify_equal((changed, got["void"]), ([], None))
    changed, got = _confirm(tmp_path / "c", _scored("r", **codex), {"models": [CODEX]})
    verify_equal((changed, got["facts"]["served_models"]), ([], [CODEX]))


def test_a_record_with_no_facts_passes_through_untouched(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    failed = {"run_id": "f", "harness": "claude", "arm": "base", "fixture": "f", "track": "t",
              "rep": 1, "attempt": 1, "void": "setup failed: no sandbox"}  # fmt: skip
    odd = {key: value for key, value in failed.items() if key != "void"} | {"run_id": "h"}
    folders = [_put(runs, "f", failed), _put(runs, "h", odd)]
    before = [(folder / "record.json").read_bytes() for folder in folders]
    verify_equal(pipe.confirm_models(runs, {}), [])
    verify_equal([(folder / "record.json").read_bytes() for folder in folders], before)


def test_build_row_and_write_rows_turn_a_setup_failure_into_a_void_row(tmp_path: Path) -> None:
    runs = tmp_path / "runs"
    failed = {"run_id": "f", "harness": "codex", "arm": "toolkit", "fixture": "f", "track": "t",
              "rep": 2, "attempt": 3, "void": "setup failed: no sandbox"}  # fmt: skip
    folder = _put(runs, "f", failed)
    row = pipe.build_row(folder, failed, TRACKS)
    verify_equal(
        (row["void"], row["accepted"], row["tokens"], row["checks"]),
        (failed["void"], False, None, {}),
    )
    verify_equal((row["rep"], row["attempt"], row["started_skills"]), (2, 3, []))
    out = tmp_path / "runs.jsonl"
    verify_equal(pipe.write_rows(runs, TRACKS, out), 1)
    lines = out.read_text(encoding="utf-8").splitlines()
    verify_equal(json.loads(lines[0])["run_id"], "f")


def test_a_row_carries_the_provider_and_stream_counts(tmp_path: Path) -> None:
    record = _scored("r", provider_errors=2, provider_efforts=["high"])
    record["facts"].update({"model_events": 5, "skipped_lines": 1})
    row = pipe.build_row(_put(tmp_path, "r", record, GOOD), record, TRACKS)
    verify_equal(
        (
            row["provider_errors"],
            row["provider_efforts"],
            row["model_events"],
            row["skipped_lines"],
        ),
        (2, ["high"], 5, 1),
    )


# E7: the spread report resamples the scored runs, void ones and runs with no tokens included.


def test_spread_report_passes_the_scored_runs_to_the_resampler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base: Doc = {"harness": "claude", "arm": "base", "fixture": "f", "track": "t", "rep": 1}
    voided = {**base, "attempt": 1, "void": "foreign model", "tokens": None, "accepted": False}
    later = {
        **base,
        "rep": 2,
        "attempt": 1,
        "void": "foreign model",
        "tokens": 5,
        "accepted": False,
    }
    kept = {**base, "rep": 3, "attempt": 1, "void": None, "tokens": None, "accepted": True}
    other = {**base, "arm": "toolkit", "rep": 4, "attempt": 1, "void": None, "tokens": 9}
    rows = [voided, later, kept, other]
    pools: list[list[Doc]] = []

    def spy(pool: list[Doc], _size: int, _draws: int, _seed: int) -> dict[str, Doc]:
        pools.append(pool)
        return {}

    monkeypatch.setattr(wv_resample, "aa_spread", spy)
    pipe.spread_report(rows, "base", pipe.Resample(size=1, draws=1, seed=1))
    verify_equal(pools, [[voided, later, kept]])
    verify(all(any(p is r for r in rows) for p in pools[0]))
