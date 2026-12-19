# taste-lint: ignore file-size, one test module for the resampler owner, its names and its numbers.
"""Owner M: the resampler lives in `wv_resample`, the spread command reads the band floor,
build_row keeps the home folder out of its text, and confirm_models keeps the first cause."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value import wv_pipeline_spread
from evals.workflow_value import wv_resample as wr
from evals.workflow_value import wv_score as ws
from tests.evals.workflow_value_score_support import row
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

MODEL = "claude-sonnet-5-5"
CODEX = "gpt-5.5"
SEED = 7
SIZE = 4
DRAWS = 50
TRACKS_DOC: Doc = {"tracks": {"t": {"rubric": [{"id": "i1"}]}}}


def _fixed_runs() -> list[Doc]:
    return [
        {
            "track": "a" if i % 2 else "b",
            "tokens": 100 + i * 7 if i % 5 else None,
            "accepted": i % 3 != 0,
            "void": False,
        }
        for i in range(12)
    ]


# M1: the moved names.


@pytest.mark.parametrize(
    "name", ["Draws", "_pools", "_draw_reading", "aa_spread", "aa_hold", "quantile"]
)
def test_the_resampler_names_are_in_wv_resample_and_not_in_wv_score(name: str) -> None:
    verify(callable(getattr(wr, name)))
    verify(not hasattr(ws, name))


def test_wv_score_does_not_import_wv_resample() -> None:
    source = Path(ws.__file__).read_text(encoding="utf-8")
    verify("wv_resample" not in source)


def test_the_names_the_report_reads_stay_in_wv_score() -> None:
    names = [
        "expected_slots",
        "missing_slots",
        "discarded",
        "aa_control",
        "aa_passes",
        "Band",
        "TrackCost",
        "Reading",
        "read_pair",
        "read_tracks",
        "track_costs",
        "scored_runs",
        "score_run",
        "NO_READING",
    ]
    verify_equal([n for n in names if not hasattr(ws, n)], [])


def test_aa_hold_gives_the_numbers_of_the_count_rule() -> None:
    # Before the count rule, track b had 25 `loses` and 0 `no reading`. One draw has an arm group
    # with 0 of 4 accepted against a base group that has accepted outcomes. The Fisher p of
    # (0, 4) against (4, 0) is 0.029, not under 0.001, so that draw is now `no reading`.
    held = wr.aa_hold(_fixed_runs(), SIZE, DRAWS, SEED, ws.Rule(ws.Band(0.5, 2.0, 1), "judged"))
    verify_equal(
        held,
        {
            "all_tie": 23,
            "draws": 50,
            "tracks": {
                "a": {"wins": 3, "ties": 41, "no reading": 0, "loses": 6},
                "b": {"wins": 0, "ties": 25, "no reading": 1, "loses": 24},
            },
        },
    )


def test_aa_spread_gives_the_numbers_it_gave_before_the_move() -> None:
    spread = wr.aa_spread(_fixed_runs(), SIZE, 20, SEED, acceptance="judged")
    verify_equal(
        [
            (t, c["pool"], c["accepted"], c["no_quotient"], len(c["ratios"]))
            for t, c in spread.items()
        ],
        [("a", 6, 4, 0, 20), ("b", 6, 4, 1, 19)],
    )
    verify_equal(spread["a"]["ratios"][0], 0.23210412147505424)
    verify_equal(spread["a"]["ratios"][-1], 5.367231638418079)


# M2: the spread command builds its band with the registered floor.


def test_band_of_reads_min_accepted_and_needs_every_field() -> None:
    verify_equal(
        ws.band_of(
            {"band": {"lo": 0.667, "hi": 1.5, "min_accepted": 5, "count_alpha": 0.001}}
        ).min_accepted,
        5,
    )
    with pytest.raises(KeyError):
        ws.band_of({"band": {"lo": 0.667, "hi": 1.5}})


def _spread_aa_passes(tmp_path: Path, protocol: Doc, capsys: pytest.CaptureFixture[str]) -> float:
    rows = tmp_path / "rows.jsonl"
    runs = [row(track="a", rep=i, tokens=100 + i, accepted=i % 2 == 0) for i in range(1, 7)]
    rows.write_text("".join(json.dumps(r) + "\n" for r in runs), encoding="utf-8")
    proto = tmp_path / "protocol.json"
    proto.write_text(json.dumps(protocol), encoding="utf-8")
    argv = [
        "spread",
        "--rows",
        str(rows),
        "--size",
        "2",
        "--draws",
        "40",
        "--acceptance",
        "judged",
        "--protocol",
        str(proto),
    ]
    verify_equal(pipe.main([*argv, "--band", "0.667", "1.5"]), 0)
    report = json.loads(capsys.readouterr().out)
    return report["claude"]["band 0.667 1.5"]["aa_passes"]


def test_spread_reports_the_hold_rate_under_the_registered_floor(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    floor_five = _spread_aa_passes(
        tmp_path,
        {"band": {"lo": 0.667, "hi": 1.5, "min_accepted": 5, "count_alpha": 0.001}},
        capsys,
    )
    verify_equal(floor_five, 1.0)  # two runs per group cannot reach 5 accepted: no reading
    floor_one = _spread_aa_passes(
        tmp_path,
        {"band": {"lo": 0.667, "hi": 1.5, "min_accepted": 1, "count_alpha": 0.001}},
        capsys,
    )
    verify(floor_one < 1.0)


# M3: no home path in a committed row.


def _record(tmp_path: Path, **over: Json) -> tuple[Path, Doc]:
    folder = tmp_path / "r"
    folder.mkdir()
    record: Doc = {
        "run_id": "r",
        "harness": "claude",
        "arm": "base",
        "fixture": "f",
        "track": "t",
        "rep": 1,
        "attempt": 1,
        "void": None,
        **over,
    }
    return folder, record


def test_build_row_replaces_the_home_folder_in_void_and_judge_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home" / "dev"
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: home))
    folder, record = _record(tmp_path, void=f"setup failed: no sandbox at {home}/box")
    judged: Doc = {"items": None, "fault": f"cannot read {home}/x", "attempts": 1, "notes": ""}
    (folder / "judge.json").write_text(json.dumps(judged), encoding="utf-8")
    built = pipe.build_row(folder, record, TRACKS_DOC)
    verify_equal(built["void"], "setup failed: no sandbox at ~/box")
    verify_equal(built["judge_fault"], "cannot read ~/x")
    verify(str(home) not in json.dumps(built))


def test_build_row_keeps_an_empty_void_and_fault_as_they_are(tmp_path: Path) -> None:
    folder, record = _record(tmp_path)
    judged: Doc = {"items": {}, "fault": "", "attempts": 1, "notes": ""}
    (folder / "judge.json").write_text(json.dumps(judged), encoding="utf-8")
    built = pipe.build_row(folder, record, TRACKS_DOC)
    verify_equal((built["void"], built["judge_fault"]), (None, None))


# M4: R-VOID causes 5 and 6, and the first cause stays.


def _scored(**over: Json) -> Doc:
    served = [] if over.get("harness") == "codex" else [MODEL]
    base: Doc = {
        "run_id": "r",
        "harness": "claude",
        "arm": "base",
        "fixture": "f",
        "track": "t",
        "rep": 1,
        "attempt": 1,
        "void": None,
        "requested_model": MODEL,
        "checks": {"c": True},
        "facts": {"session": "s-r", "served_models": served, "error": None},
        "observation": {"deliverable": "text"},
    }
    return {**base, **over}


def _confirm(tmp_path: Path, record: Doc, entry: Json) -> tuple[list[str], Doc]:
    folder = tmp_path / "runs" / "r"
    folder.mkdir(parents=True)
    path = folder / "record.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    served: Doc = {"s-r": entry} if entry is not None else {}
    changed = pipe.confirm_models(tmp_path / "runs", served, finalize_missing=True)
    return changed, json.loads(path.read_text(encoding="utf-8"))


def test_a_void_record_keeps_its_first_cause_and_its_file(tmp_path: Path) -> None:
    record = _scored(void="arm assert failed: skill listing")
    record["facts"]["error"] = "error_during_execution"
    changed, got = _confirm(tmp_path, record, {"models": ["other"], "errors": 3})
    verify_equal((changed, got["void"]), ([], "arm assert failed: skill listing"))
    verify("provider_errors" not in got)


def test_a_foreign_model_outranks_a_provider_error(tmp_path: Path) -> None:
    record = _scored()
    record["facts"]["error"] = "error_during_execution"
    changed, got = _confirm(tmp_path, record, {"models": ["other"], "errors": 3})
    verify_equal(changed, ["r"])
    verify(got["void"].startswith("foreign model"))


def test_a_codex_error_with_failed_requests_is_a_provider_error_not_unconfirmed(
    tmp_path: Path,
) -> None:
    record = _scored(harness="codex", requested_model=CODEX)
    record["facts"]["error"] = "turn failed"
    changed, got = _confirm(tmp_path, record, {"errors": 2})
    verify_equal((changed, got["void"]), (["r"], "provider error: 2 failed requests"))


def test_a_codex_error_with_no_row_and_no_timeout_is_not_confirmed(tmp_path: Path) -> None:
    record = _scored(harness="codex", requested_model=CODEX)
    record["facts"]["error"] = "turn failed"
    changed, got = _confirm(tmp_path, record, None)
    verify_equal((changed, got["void"]), (["r"], "served model not confirmed by the provider log"))


def test_candidate_bands_keep_the_registered_floor_and_count_level() -> None:
    cfg = {"band": {"lo": 0.6, "hi": 1.667, "min_accepted": 7, "count_alpha": 0.01}}
    verify_equal(pipe.candidate_bands(cfg, [(0.5, 2.0)]), [ws.Band(0.5, 2.0, 7, 0.01)])
    verify_equal(pipe.candidate_bands(cfg, []), [])


@pytest.mark.parametrize("edges", [("1.5", "0.5"), ("0.5", "0.9"), ("-1", "3")])
def test_spread_refuses_edges_that_are_no_band(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], edges: tuple[str, str]
) -> None:
    rows = tmp_path / "rows.jsonl"
    rows.write_text("", encoding="utf-8")
    proto = tmp_path / "protocol.json"
    band = {"lo": 0.6, "hi": 1.667, "min_accepted": 1, "count_alpha": 0.001}
    proto.write_text(json.dumps({"band": band}), encoding="utf-8")
    argv = [
        "spread",
        "--rows",
        str(rows),
        "--size",
        "2",
        "--acceptance",
        "judged",
        "--protocol",
        str(proto),
    ]
    verify_equal(pipe.main([*argv, "--band", *edges]), 2)
    err = capsys.readouterr().err
    verify(err.startswith("error: spread input is not valid:") and "band needs" in err, err)


def test_spread_reads_its_bands_with_the_registered_floor_and_count_level(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[ws.Band]] = []

    def record(*given: list[ws.Band]) -> dict[str, str]:
        seen.append(given[-1])
        return {}

    monkeypatch.setattr(wv_pipeline_spread, "spread_report", record)
    rows = tmp_path / "rows.jsonl"
    rows.write_text("", encoding="utf-8")
    proto = tmp_path / "protocol.json"
    band = {"lo": 0.6, "hi": 1.667, "min_accepted": 7, "count_alpha": 0.01}
    proto.write_text(json.dumps({"band": band}), encoding="utf-8")
    argv = [
        "spread",
        "--rows",
        str(rows),
        "--size",
        "2",
        "--acceptance",
        "judged",
        "--protocol",
        str(proto),
    ]
    verify_equal(pipe.main([*argv, "--band", "0.5", "2.0"]), 0)
    verify_equal(seen, [[ws.Band(0.5, 2.0, 7, 0.01)]])
    verify_equal(capsys.readouterr().out.strip(), "{}")
