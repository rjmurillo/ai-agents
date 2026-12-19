"""Tests for the void causes of confirm_models, the setup-failure row, and the spread report.

No test starts a model.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value import wv_resample
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Doc, Json

from tests.evals.workflow_value_pipeline_support import CODEX, GOOD, MODEL, TRACKS, _put, _scored

# E3: confirm_models applies R-VOID causes 4, 5, and 6.


def _confirm(tmp_path: Path, record: Doc, entry: Json) -> tuple[list[str], Doc]:
    runs = tmp_path / "runs"
    _put(runs, "r", record)
    changed = pipe.confirm_models(
        runs, {"s-r": entry} if entry is not None else {}, finalize_missing=True
    )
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


def _unconfirmed_codex(**over: Json) -> Doc:
    record = _scored("r", harness="codex", requested_model=CODEX, **over)
    record["facts"]["served_models"] = []
    return record


def test_a_codex_attempt_with_no_row_is_void_unless_it_timed_out(tmp_path: Path) -> None:
    changed, got = _confirm(tmp_path / "a", _unconfirmed_codex(), None)
    verify_equal((changed, got["void"]), (["r"], "served model not confirmed by the provider log"))
    changed, got = _confirm(tmp_path / "b", _unconfirmed_codex(timed_out=True), None)
    verify_equal((changed, got["void"]), ([], None))
    changed, got = _confirm(tmp_path / "c", _unconfirmed_codex(), {"models": [CODEX]})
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


def test_a_later_provider_export_can_confirm_a_previously_missing_model(tmp_path: Path) -> None:
    record = _unconfirmed_codex()
    folder = _put(tmp_path, "r", record)
    before = (folder / "record.json").read_bytes()
    verify_equal(pipe.confirm_models(tmp_path, {}), [])
    verify_equal((folder / "record.json").read_bytes(), before)
    verify_equal(pipe.confirm_models(tmp_path, {}, finalize_missing=True), ["r"])
    verify_equal(pipe.confirm_models(tmp_path, {}), [])
    verify_equal(pipe.confirm_models(tmp_path, {"s-r": {"models": [CODEX], "tokens": 42}}), [])
    saved = json.loads((folder / "record.json").read_text(encoding="utf-8"))
    verify_equal(
        (saved["void"], saved["facts"]["served_models"], saved["provider_tokens"]),
        (None, [CODEX], 42),
    )


def test_provider_usage_is_retained_without_reversing_an_observer_fault(tmp_path: Path) -> None:
    fault = "observer fault: stderr write failed"
    record = _scored("r", harness="codex", requested_model=CODEX, void=fault)
    changed, saved = _confirm(tmp_path, record, {"models": [CODEX], "tokens": 42})
    verify_equal(changed, [])
    verify_equal((saved["void"], saved["provider_tokens"]), (fault, 42))


@pytest.mark.parametrize("harness", ["claude", "codex"])
def test_a_partial_export_keeps_previous_provider_usage(tmp_path: Path, harness: str) -> None:
    model = CODEX if harness == "codex" else MODEL
    record = _scored("r", harness=harness, requested_model=model, provider_tokens=42)
    record["facts"]["served_models"] = [model]
    changed, saved = _confirm(tmp_path, record, None)
    verify_equal((changed, saved["void"], saved["provider_tokens"]), ([], None, 42))


def test_judge_waits_for_a_frozen_codex_attempts_provider_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*_args: Json) -> Doc:
        pytest.fail("an unconfirmed attempt must not call the judge")

    folder = _put(tmp_path, "r", _unconfirmed_codex())
    monkeypatch.setattr(pipe, "judge_one", unexpected)
    verify_equal(pipe.run_judge(tmp_path, TRACKS, {"status": "frozen"}, 1), 1)
    verify(not (folder / "judge.json").exists())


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
    record = _scored("r", provider_errors=2, provider_efforts=["high"], protocol_sha256="digest")
    record["facts"].update({"model_events": 5, "skipped_lines": 1})
    row = pipe.build_row(_put(tmp_path, "r", record, GOOD), record, TRACKS)
    verify_equal(row["protocol_sha256"], "digest")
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

    def spy(
        pool: list[Doc], _size: int, _draws: int, _seed: int, _acceptance: str
    ) -> dict[str, Doc]:
        pools.append(pool)
        return {}

    monkeypatch.setattr(wv_resample, "aa_spread", spy)
    pipe.spread_report(rows, "base", pipe.Resample(size=1, draws=1, seed=1), "judged")
    verify_equal(pools, [[voided, later, kept]])
    verify(all(any(p is r for r in rows) for p in pools[0]))
