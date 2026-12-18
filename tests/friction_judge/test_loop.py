"""Ledger decision rules, record parsing, and the command line."""

from __future__ import annotations

from typing import TYPE_CHECKING, Unpack

import pytest

from scripts.friction_judge import ledger
from scripts.friction_judge.__main__ import main
from tests.friction_judge.fake_github import CycleFields, cycle_record
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import CadenceConfig, CommentRow, CycleRecord, Decision

CADENCE: CadenceConfig = {"initial_minutes": 360, "backoff_factor": 2, "max_minutes": 1440}
CONTINUE: Decision = {"action": "continue", "cadence_minutes": 360, "reason": "no rule fired"}
USAGE_EXIT = 2
ORDER_EXIT = 1


def _current(**overrides: Unpack[CycleFields]) -> CycleRecord:
    fields = CycleFields(scan_tokens=100)
    fields.update(overrides)
    return cycle_record(**fields)


def test_first_cycle_continues() -> None:
    expect_equal(ledger.decide([], _current(), CADENCE)["action"], "continue")


def test_two_empty_cycles_lower_the_cadence_to_the_cap() -> None:
    prior = [cycle_record(new_filed=[], friction_tokens=0)]
    expect_equal(
        ledger.decide(prior, _current(), CADENCE),
        {
            "action": "lower_cadence",
            "cadence_minutes": 720,
            "token_check": "not_comparable",
            "reason": "two consecutive cycles filed no new friction",
        },
    )
    capped = ledger.decide(prior, _current(cadence_minutes=1440), CADENCE)
    expect_equal(capped["action"], "continue")


def test_one_empty_cycle_after_a_productive_one_continues() -> None:
    decision = ledger.decide([cycle_record(new_filed=[5])], _current(), CADENCE)
    expect_equal(decision["action"], "continue")


def test_new_friction_resets_a_lowered_cadence() -> None:
    decision = ledger.decide(
        [cycle_record(new_filed=[])], _current(cadence_minutes=1440, new_filed=[9]), CADENCE
    )
    expect_equal((decision["action"], decision["cadence_minutes"]), ("reset_cadence", 360))


def test_scan_costlier_than_prior_friction_aborts() -> None:
    decision = ledger.decide(
        [cycle_record(new_filed=[1], friction_tokens=50)], _current(scan_tokens=51), CADENCE
    )
    expect_equal(decision["action"], "abort")
    expect_equal(decision["token_check"], "scan_over_friction")


def test_unmeasured_scan_cost_is_recorded_and_does_not_abort() -> None:
    decision = ledger.decide(
        [cycle_record(new_filed=[1], friction_tokens=50)], _current(scan_tokens=None), CADENCE
    )
    expect_equal(
        (decision["action"], decision["token_check"]), ("continue", "scan_cost_unmeasured")
    )


def test_scan_cheaper_than_prior_friction_continues() -> None:
    decision = ledger.decide(
        [cycle_record(new_filed=[1], friction_tokens=50)], _current(scan_tokens=50), CADENCE
    )
    expect_equal((decision["action"], decision["token_check"]), ("continue", "scan_under_friction"))


@pytest.mark.parametrize("down", [("hub", "transcripts"), ("hub", "actions")])
def test_no_route_to_records_aborts(down: tuple[str, str]) -> None:
    sources = {
        name: "unavailable: x" if name in down else "ok"
        for name in ("hub", "actions", "transcripts")
    }
    decision = ledger.decide([], _current(sources=sources), CADENCE)
    expect_equal(decision["action"], "abort")
    expect("no route" in decision["reason"], f"the abort reason is {decision['reason']!r}")


def test_a_capped_read_counts_as_a_read_source() -> None:
    sources = {
        "hub": "unavailable: x",
        "actions": "ok (incomplete history: .github/workflows/ci.yml (page cap))",
        "transcripts": "ok",
    }
    decision = ledger.decide([], _current(sources=sources), CADENCE)
    expect_equal(decision["action"], "continue")
    expect(not ledger.source_up("okay"), "only ok or ok (<note>) is a read source")


def test_one_source_down_does_not_abort() -> None:
    sources = {"hub": "unavailable: x", "actions": "ok", "transcripts": "ok"}
    decision = ledger.decide([], _current(sources=sources), CADENCE)
    expect_equal(decision["action"], "continue")


def test_records_round_trip_through_comments() -> None:
    record = cycle_record(cycle_id="c1", decision=CONTINUE)
    forged = cycle_record(cycle_id="forged", decision=CONTINUE)
    comments: list[CommentRow] = [
        {"author": "judge", "body": "unrelated"},
        {"author": "judge", "body": ledger.render_record(record)},
        {"author": "mallory", "body": ledger.render_record(forged)},
        {"author": "judge", "body": f"{ledger.CYCLE_MARKER}\n```json\n{{bad\n```"},
    ]
    expect_equal(ledger.parse_records(comments, "judge"), [record])
    expect_equal(ledger.parse_records(comments, ""), [])


def test_bad_config_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["--config", str(tmp_path / "missing.json"), "file", "--run-dir", str(tmp_path)])
    expect_equal(code, USAGE_EXIT)
    expect("cannot read config" in capsys.readouterr().err, "the config error is not reported")


def test_bad_duplicate_pair_exits_2(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as caught:
        main(["file", "--run-dir", str(tmp_path), "--duplicate", "nokey"])
    expect_equal(caught.value.code, USAGE_EXIT)


@pytest.mark.parametrize("payload", ["{}", '["a"]', '[{"scorer": "x"}, 7]'])
def test_verdicts_must_be_a_list_of_objects(tmp_path: Path, payload: str) -> None:
    verdicts = tmp_path / "v.json"
    verdicts.write_text(payload, encoding="utf-8")
    code = main(["ingest", "--run-dir", str(tmp_path), "--verdicts", str(verdicts)])
    expect_equal(code, USAGE_EXIT)


def test_non_utf8_config_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = tmp_path / "c.json"
    config.write_bytes(b"\xff\xfe{}")
    code = main(["--config", str(config), "file", "--run-dir", str(tmp_path)])
    expect_equal(code, USAGE_EXIT)
    expect("cannot read config" in capsys.readouterr().err, "the config error is not reported")


def test_non_utf8_verdicts_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    verdicts = tmp_path / "v.json"
    verdicts.write_bytes(b"\xff\xfe[]")
    code = main(["ingest", "--run-dir", str(tmp_path), "--verdicts", str(verdicts)])
    expect_equal(code, USAGE_EXIT)
    expect("cannot read verdicts" in capsys.readouterr().err, "the verdicts error is not reported")


def test_record_out_of_order_exits_1(run_dir: Path, tmp_path: Path) -> None:
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("", encoding="utf-8")
    code = main(["record", "--run-dir", str(run_dir), "--scan-transcript", str(transcript)])
    expect_equal(code, ORDER_EXIT)
