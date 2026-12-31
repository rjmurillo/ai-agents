"""Tests for the gate-sweep replay in ``evals/pytest_sweep_fanout``."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from evals.pytest_sweep_fanout import replay
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    import pytest

_OVER = 500.0
_NEAR = 485.0
_TREND: replay.Breach = {"gate": "trend", "key": replay.MODULE, "previous_unknown": False}
_LEG: replay.Breach = {"gate": "leg", "key": "split-1", "previous_unknown": False}
_USUAL = [40.0]


def _run(sweeps: list[float], *breaches: replay.Breach, leg: float = 300.0) -> replay.Run:
    return {
        "id": 1,
        "failed": bool(breaches),
        "legs": {"split-1": leg, "split-2": 200.0},
        "module_leg": "split-1",
        "sweeps": sweeps,
        "other_seconds": 2.0,
        "breaches": list(breaches),
    }


def _last_fails(*runs: replay.Run, workers: float = replay.WORKERS) -> bool:
    return replay.replay(list(runs), 1, workers)[-1]


def _recorded_runs() -> list[replay.Run]:
    runs: list[replay.Run] = json.loads((replay.HERE / "runs.json").read_text(encoding="utf-8"))
    return runs


def test_the_unchanged_fan_out_reproduces_every_recorded_run() -> None:
    runs = _recorded_runs()
    expect_equal(replay.replay(runs, replay.WORKERS), [run["failed"] for run in runs])


def test_one_sweep_clears_a_breach_that_only_extra_sweeps_caused() -> None:
    history = [_run(_USUAL) for _ in range(5)]
    expect(not _last_fails(*history, _run(_USUAL * 3, _TREND)), "the extra sweeps still count")


def test_one_slow_sweep_stays_a_breach() -> None:
    history = [_run(_USUAL) for _ in range(5)]
    expect(_last_fails(*history, _run([120.0, 40.0], _TREND)), "one slow sweep was cleared")


def test_a_breach_with_no_history_stays_a_breach() -> None:
    expect(_last_fails(_run(_USUAL * 2, _TREND)), "a run with no history was cleared")


def test_a_breach_of_another_module_stays_a_breach() -> None:
    other: replay.Breach = {**_TREND, "key": "tests/test_other.py"}
    expect(_last_fails(_run(_USUAL), _run(_USUAL * 2, other)), "another module was cleared")


def test_a_failure_outside_the_gates_keeps_its_result() -> None:
    failed: replay.Run = {**_run(_USUAL * 2), "failed": True}
    expect(_last_fails(failed), "a failure outside the gates was cleared")


def test_a_dropped_sweep_shortens_its_leg_only_with_the_leg_effect() -> None:
    runs = [_run(_USUAL, leg=_NEAR), _run(_USUAL * 2, _LEG, leg=_NEAR)]
    expect(not _last_fails(*runs), "the dropped sweep did not shorten the leg")
    expect(_last_fails(*runs, workers=float("inf")), "the leg got shorter without the effect")


def test_a_leg_breach_needs_the_previous_run_over_the_limit() -> None:
    before = _run(_USUAL * 2, leg=_NEAR)
    expect(not _last_fails(before, _run(_USUAL, _LEG, leg=_OVER)), "one slow leg run failed")


def test_an_unknown_previous_run_counts_as_a_breach() -> None:
    unknown: replay.Breach = {**_LEG, "previous_unknown": True}
    expect(_last_fails(_run(_USUAL), _run(_USUAL, unknown, leg=_OVER)), "unknown passed")


def test_main_reports_the_rate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(replay, "sweep_tests", lambda *_: ["one"])
    expect_equal(replay.main(), 0)
    report = json.loads(capsys.readouterr().out)
    expect_equal((report["recorded"]["failed"], report["replayed"]["failed"]), (37, 30))


def test_main_exits_two_when_the_probe_is_broken(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_: str) -> list[str]:
        message = "no test reached the sweep"
        raise ValueError(message)

    monkeypatch.setattr(replay, "sweep_tests", broken)
    expect_equal(replay.main(), 2)
    expect("no test reached the sweep" in capsys.readouterr().err, "the probe error is not named")


def test_main_exits_two_when_the_record_is_not_reproduced(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(replay, "sweep_tests", lambda *_: ["one"])
    monkeypatch.setattr(replay, "replay", lambda *_: [])
    expect_equal(replay.main(), 2)
    expect("does not reproduce" in capsys.readouterr().err, "the mismatch is not named")
