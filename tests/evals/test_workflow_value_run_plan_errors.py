"""Tests for the plan checks that a run makes before its first paid attempt.

`plan_slots` reads `--reps 0` as no `--reps`, and it gives a slot two times when a
selector names a value two times. A paid run must refuse both plans before the start
checks, the asset build, and the first attempt. The `no_spend` fixture fails a test that
goes past the plan checks.
"""

from __future__ import annotations

import argparse
import json
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_attempts, wv_run, wv_run_start
from evals.workflow_value.wv_run_plan import Slot
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path

    from evals.workflow_value.wv_types import Json

TASKS = json.loads((wv_run.HERE / "tasks.json").read_text(encoding="utf-8"))
FIXTURE = TASKS["scored_fixtures"][0]
TRACK = min(TASKS["tracks"])
ONE_SLOT = f"claude-base-{FIXTURE}-{TRACK}-r1"
PAST_THE_PLAN = "the start checks ran"


def _argv(out: Path, **selectors: list[str]) -> list[str]:
    chosen = {
        "harness": ["claude"],
        "arms": ["base"],
        "fixtures": [FIXTURE],
        "tracks": [TRACK],
        "reps": ["1"],
        **selectors,
    }
    argv = ["run", "--out", str(out)]
    for flag, values in chosen.items():
        argv += [f"--{flag}", *values]
    return argv


def _args(reps: int | None) -> argparse.Namespace:
    return argparse.Namespace(reps=reps)


def _slots(count: int) -> list[Slot]:
    return [Slot("claude", "base", FIXTURE, TRACK, rep) for rep in range(1, count + 1)]


@pytest.fixture
def no_spend(monkeypatch: Json) -> None:
    """Fail the test when a run reaches the start checks, the asset build, or the pools."""

    def refuse(*_args: Json, **_kwargs: Json) -> None:
        pytest.fail("the run went past the plan checks")

    monkeypatch.setattr(wv_attempts, "start_errors", refuse)
    monkeypatch.setattr(wv_run_start, "_build", refuse)
    monkeypatch.setattr(wv_run, "_drive", refuse)


@pytest.mark.usefixtures("no_spend")
def test_a_run_with_zero_reps_stops_before_the_start_checks(tmp_path: Path, capsys: Json) -> None:
    out = tmp_path / "out"
    code = wv_run.main(_argv(out, reps=["0"]))
    verify_equal(code, 2)
    verify("--reps 0" in capsys.readouterr().err)
    verify(not out.exists())


@pytest.mark.usefixtures("no_spend")
@pytest.mark.parametrize(
    "selector",
    [
        {"harness": ["claude", "claude"]},
        {"fixtures": [FIXTURE, FIXTURE]},
        {"tracks": [TRACK, TRACK]},
    ],
    ids=["harness", "fixtures", "tracks"],
)
def test_a_run_with_a_slot_named_two_times_stops_before_the_start_checks(
    selector: dict[str, list[str]], tmp_path: Path, capsys: Json
) -> None:
    out = tmp_path / "out"
    code = wv_run.main(_argv(out, **selector))
    verify_equal(code, 2)
    err = capsys.readouterr().err
    verify("1 slot is in the plan more than one time" in err)
    verify(ONE_SLOT in err)
    verify(not out.exists())


@pytest.mark.usefixtures("no_spend")
def test_a_run_with_a_negative_rep_count_exits_with_code_2(tmp_path: Path) -> None:
    verify_equal(wv_run.main(_argv(tmp_path / "out", reps=["-1"])), 2)


def test_a_run_with_distinct_slots_goes_on_to_the_start_checks(
    tmp_path: Path, monkeypatch: Json, capsys: Json
) -> None:
    monkeypatch.setattr(wv_attempts, "start_errors", lambda *_a, **_k: [PAST_THE_PLAN])
    code = wv_run.main(_argv(tmp_path / "out", arms=["base", "base"]))
    verify_equal(code, 2)
    verify_equal(capsys.readouterr().err, f"error: {PAST_THE_PLAN}\n")


@pytest.mark.parametrize("reps", [0, -1])
def test_plan_errors_names_a_rep_count_below_1(reps: int) -> None:
    verify_equal(
        wv_run_start.plan_errors(_args(reps), _slots(1), TASKS),
        [f"--reps {reps}: the number of reps must be 1 or more"],
    )


@pytest.mark.parametrize("reps", [None, 1, 10])
def test_plan_errors_gives_no_line_for_distinct_slots(reps: int | None) -> None:
    verify_equal(wv_run_start.plan_errors(_args(reps), _slots(3), TASKS), [])


def test_plan_errors_counts_each_repeated_slot_one_time_and_names_at_most_five() -> None:
    slots = _slots(7)
    errors = wv_run_start.plan_errors(_args(None), [*slots, *slots, *slots[:2]], TASKS)
    names = ", ".join(slot.name() for slot in slots[:5])
    verify_equal(errors, [f"7 slots are in the plan more than one time, for example {names}"])


def test_plan_errors_gives_the_rep_line_and_the_slot_line_together() -> None:
    errors = wv_run_start.plan_errors(_args(0), _slots(1) * 2, TASKS)
    verify_equal(
        errors,
        [
            "--reps 0: the number of reps must be 1 or more",
            f"1 slot is in the plan more than one time, for example {ONE_SLOT}",
        ],
    )
