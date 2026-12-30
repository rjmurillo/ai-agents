"""The one-sided exact test behind the live check, and the simulation of its error rate."""

from __future__ import annotations

import json
from fractions import Fraction
from math import comb

import pytest

from scripts.friction_judge import drop_simulation
from scripts.friction_judge.merge_verdict import (
    AFTER_RUNS,
    LEVEL,
    Group,
    judge,
    most_failures,
    shows_drop,
)
from scripts.utils.resampling import sample_stream
from tests.lib.expectations import expect, expect_equal

CLUSTER_SHARE = 0.5


@pytest.mark.parametrize(
    ("before", "limit"),
    [
        (Group(37, 195), 9),
        (Group(20, 20), 81),
        # The smallest number of failures in 300 runs that can show a drop is 13.
        (Group(13, 300), 0),
        (Group(12, 300), None),
        (Group(10, 300), None),
        (Group(0, 50), None),
        (Group(0, 0), None),
    ],
)
def test_the_limit_for_100_runs(before: Group, limit: int | None) -> None:
    expect_equal(most_failures(before), limit)


def test_a_result_exactly_at_the_level_shows_a_drop() -> None:
    # 1 of 40 ways puts the one failure in the first group of 1 run: p is 39/40 there, and
    # with 39 runs after the merge no failure among them has the chance 1/40.
    expect_equal(Fraction(1, comb(40, 1)), LEVEL)
    expect(shows_drop(Group(1, 1), Group(0, 39)), "p equals the level")
    expect(not shows_drop(Group(1, 1), Group(0, 38)), "p is above the level")


@pytest.mark.parametrize(
    ("before", "after", "verdict", "words"),
    [
        (Group(37, 195), Group(9, AFTER_RUNS), (True, True, 9), "Drop shown: 37 of 195"),
        (Group(37, 195), Group(10, AFTER_RUNS), (True, False, 9), "does not say that the fix"),
        (Group(37, 195), Group(0, 99), (False, None, 9), "99 of those runs have ended"),
        (Group(10, 300), Group(0, 0), (True, False, None), "does not say that the fix"),
        (Group(0, 0), Group(0, AFTER_RUNS), (False, None, None), "No run in the 7 days"),
    ],
)
def test_the_verdict_and_its_reason(
    before: Group, after: Group, verdict: tuple[bool, bool | None, int | None], words: str
) -> None:
    seen = judge(before, after, settled=True)
    expect_equal((seen.measurable, seen.moved, seen.most_failures), verdict)
    expect(words in seen.reason, seen.reason)


def test_a_rare_finding_waits_until_the_runs_before_the_merge_are_settled() -> None:
    seen = judge(Group(12, 299), Group(0, 0), settled=False)
    expect_equal((seen.measurable, seen.moved, seen.most_failures), (False, None, None))
    expect("can still be open" in seen.reason, seen.reason)


def test_the_cluster_case_puts_the_merge_in_a_bad_period() -> None:
    shares = []
    for case in drop_simulation.CASES[:2]:
        stream = sample_stream(1)
        trials = [drop_simulation.draw(case, stream) for _ in range(200)]
        shares.append(sum(sum(trial.before[-10:]) for trial in trials) / 2000)
    expect(shares[1] >= CLUSTER_SHARE > shares[0] * 2, str(shares))


def test_the_simulation_repeats_and_keeps_its_order(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(drop_simulation, "TRIALS", 400)
    outputs = []
    for _ in range(2):
        expect_equal(drop_simulation.main(), 0)
        outputs.append(json.loads(capsys.readouterr().out))
    expect_equal(outputs[0], outputs[1])
    shares = outputs[0]["drop_shown"]
    order = [drop_simulation.CASES[index].name for index in (0, 2, 6, 7)]
    calm, recent, half, quarter = (shares[name] for name in order)
    expect(float(LEVEL) < calm < recent < half < quarter, str(shares))
