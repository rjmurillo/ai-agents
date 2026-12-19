"""Tests for ADR-132 rule 2 in the report: the gated gate line, the advisory label, cost-only
tracks, the withheld verdict, and the exact band edge.

Each expected value is worked by hand from the rows that the test builds.
"""

from __future__ import annotations

import pytest

from evals.workflow_value import wv_report_cells, wv_report_gate, wv_report_sections, wv_score
from tests.evals.workflow_value_gate_support import DRAFT, SPLITS, TASKS, _complete, _line, _render
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

ADVISORY = "Advisory: not part of the gated signal"
EDGE = wv_score.Band(0.6, 1.667, min_accepted=20)
LOW = wv_score.Band(0.6, 1.667, min_accepted=1)


def _cost(accepted: int, tokens: int, runs: int | None = None) -> wv_score.TrackCost:
    return wv_score.TrackCost(
        runs if runs is not None else accepted, accepted, tokens, tokens, 0, None, 0, 0, 0.0
    )


# R12-11: the band compares exact ratios, so the size of the totals cannot change a verdict.


@pytest.mark.parametrize("tokens", [7, 50, 50_000, 5_000_000_000])
def test_a_ratio_on_the_low_edge_wins_whatever_the_size_of_the_totals(tokens: int) -> None:
    arm, base = _cost(35, tokens), _cost(21, tokens)
    verify_equal(wv_score.read_pair(arm, base, EDGE, "judged").verdict, wv_score.WINS)


@pytest.mark.parametrize("tokens", [1000, 1_000_000])
def test_a_ratio_on_the_high_edge_loses_whatever_the_size_of_the_totals(tokens: int) -> None:
    arm, base = _cost(1, tokens * 1667), _cost(1, tokens * 1000)
    verify_equal(wv_score.read_pair(arm, base, LOW, "judged").verdict, wv_score.LOSES)


def test_a_ratio_just_inside_each_edge_ties() -> None:
    inside_low = wv_score.read_pair(_cost(1, 601), _cost(1, 1000), LOW, "judged")
    inside_high = wv_score.read_pair(_cost(1, 1666), _cost(1, 1000), LOW, "judged")
    verify_equal((inside_low.verdict, inside_high.verdict), (wv_score.TIES, wv_score.TIES))


def test_the_printed_ratio_keeps_its_float_value() -> None:
    reading = wv_score.read_pair(_cost(35, 50_000), _cost(21, 50_000), EDGE, "judged")
    verify_equal(reading.ratio, (50_000 / 35) / (50_000 / 21))


# G2 and rule 2.2: the gate line and the track verdicts read the gated acceptance.


def _toolkit_judged_off(rows: list) -> list:
    """Fail the judge on every toolkit row of review-pr. The checks still pass.

    Returns:
        The rows, with the toolkit rows of review-pr judged off.
    """
    return [
        {**r, "accepted": False} if r["arm"] == "toolkit" and r["track"] == "review-pr" else r
        for r in rows
    ]


def _evidence(rows: list) -> wv_report_cells.Evidence:
    return wv_report_cells.evidence(rows, DRAFT, TASKS, SPLITS)


def test_the_track_verdict_reads_the_gated_acceptance_and_the_judged_one_stays_advisory() -> None:
    evidence = _evidence(_toolkit_judged_off(_complete()))
    key = ("claude", "toolkit", "review-pr")
    verify_equal(evidence.tracks.costs[key].acceptance, "gated")
    verify_equal(evidence.tracks.readings[key].verdict, wv_score.WINS)
    verify_equal(evidence.tracks.judged_costs[key].accepted, 0)
    verify(
        evidence.tracks.advisory[key].verdict != wv_score.WINS, str(evidence.tracks.advisory[key])
    )


def test_a_judge_only_failure_does_not_move_the_gate_line() -> None:
    line = _line(_render(_toolkit_judged_off(_complete())), "Release gate:")
    verify_equal(line, _line(_render(_complete()), "Release gate:"))


def test_a_failed_check_moves_the_gate_line() -> None:
    rows = [
        {**r, "checks": {"deliverable_exists": False}}
        if r["arm"] == "toolkit" and r["track"] in {"review-pr", "triage-pr-comments"}
        else r
        for r in _complete()
    ]
    verify(
        _line(_render(rows), "Release gate:") != _line(_render(_complete()), "Release gate:"),
        "the gate line ignored failed checks",
    )


# Rule 2.3: the judged verdict stands beside each gated verdict, with the exact label.


def test_each_gated_verdict_carries_the_advisory_label_and_the_judged_verdict() -> None:
    evidence = _evidence(_toolkit_judged_off(_complete()))
    text = "\n".join(wv_report_sections.verdict_lines(evidence))
    row = next(x for x in text.splitlines() if x.startswith("| review-pr |"))
    verify(f"{ADVISORY}: judged accepted 0" in row, row)
    verify_equal(wv_report_cells.ADVISORY_LABEL, ADVISORY)


def test_the_track_table_has_an_advisory_column() -> None:
    header = next(x for x in _render(_complete()).splitlines() if x.startswith("| Track | Arm |"))
    verify(f"| {ADVISORY} |" in header, header)


def test_the_tag_verdicts_carry_the_label_too() -> None:
    text = _render(_complete())
    section = text.split("## Verdict per task tag", 1)[1].split("\n## ", 1)[0]
    verify(ADVISORY in section, section[:400])


# Rule 2.4: a track where every arm has gated acceptance of 100 percent compares cost only.


def test_full_gated_acceptance_in_every_arm_says_the_verdict_compares_cost_only() -> None:
    lines = [x for x in _render(_complete()).splitlines() if "compares cost only" in x]
    verify(any("claude" in x and "review-pr" in x for x in lines), str(lines))


def test_a_failed_gated_run_in_one_arm_removes_the_cost_only_line_of_that_track() -> None:
    rows = _complete()
    first = next(
        i for i, r in enumerate(rows) if r["arm"] == "toolkit" and r["track"] == "review-pr"
    )
    rows[first] = {**rows[first], "checks": {"deliverable_exists": False}}
    only = _evidence(rows).tracks.cost_only
    verify(("claude", "review-pr") not in only and ("codex", "review-pr") in only, str(only))
    verify(("claude", "babysit-pr") in only, "lost the other track")


def test_a_judge_only_failure_leaves_the_cost_only_line_in_place() -> None:
    only = _evidence(_toolkit_judged_off(_complete())).tracks.cost_only
    verify(("claude", "review-pr") in only, "gated acceptance is still full")


def test_a_cell_with_no_runs_is_not_full() -> None:
    costs = {("claude", "base", "t1"): _cost(0, 0, runs=0)._replace(acceptance="gated")}
    verify_equal(wv_report_cells.cost_only_pairs(costs), frozenset())


def test_cost_only_ignores_costs_counted_under_the_judged_acceptance() -> None:
    costs = {("claude", "base", "t1"): _cost(2, 10)}
    verify_equal(wv_report_cells.cost_only_pairs(costs), frozenset())


# G1 and rule 2.5: a failed A/A control, or an A/A cell with no reading, prints no verdict.


def _aa_off(track: str, harness: str = "claude") -> list:
    return [
        {**r, "tokens": 3000}
        if (r["harness"], r["arm"], r["track"]) == (harness, "aa", track)
        else r
        for r in _complete()
    ]


def test_a_failed_aa_control_prints_no_track_verdict_for_its_harness() -> None:
    readings = _evidence(_aa_off("review-pr")).tracks.readings
    claude = [r for k, r in readings.items() if k[0] == "claude"]
    codex = [r for k, r in readings.items() if k[0] == "codex"]
    verify(claude and all(r.verdict == wv_score.NO_READING for r in claude), str(claude))
    verify(any(r.verdict != wv_score.NO_READING for r in codex), "codex lost its verdicts")
    verify(all("A/A control does not hold" in r.note for r in claude), str(claude[0]))


CLAUDE_COLUMN = 2  # the first cell after the track name


def test_a_failed_aa_control_prints_no_verdict_in_the_report() -> None:
    text = _render(_aa_off("review-pr"))
    section = text.split("## Verdict per workflow track", 1)[1].split("\n## ", 1)[0]
    row = next(x for x in section.splitlines() if x.startswith("| review-pr |"))
    claude_cell = row.split("|")[CLAUDE_COLUMN]
    verify("toolkit no reading" in claude_cell, claude_cell)
    verify("toolkit wins" not in claude_cell and "toolkit ties" not in claude_cell, claude_cell)


def test_a_failed_aa_control_reaches_the_judged_advisory_verdicts_too() -> None:
    advisory = _evidence(_aa_off("review-pr")).tracks.advisory
    claude = [r for k, r in advisory.items() if k[0] == "claude"]
    verify(all(r.verdict == wv_score.NO_READING for r in claude), str(claude))


def _no_reading_aa(track: str) -> list:
    return [
        {**r, "accepted": False, "gated": False}
        if r["harness"] == "claude" and r["track"] == track and r["arm"] in {"aa", "base"}
        else r
        for r in _complete()
    ]


def test_a_track_whose_aa_cell_has_no_reading_gets_no_verdict() -> None:
    readings = _evidence(_no_reading_aa("plan-feature")).tracks.readings
    unread = readings["claude", "toolkit", "plan-feature"]
    verify_equal(unread.verdict, wv_score.NO_READING)
    verify("A/A cell of this track reads no reading" in unread.note, unread.note)
    verify_equal(readings["claude", "toolkit", "review-pr"].verdict, wv_score.WINS)


def test_withhold_verdicts_leaves_a_name_that_is_not_registered_alone() -> None:
    reading = wv_score.Reading(wv_score.WINS, 0.5, 0.5, flagged=False, note="")
    control = {"holds": False, "no_reading": [], "readings": {}, "missing": ["t1"]}
    kept = wv_score.withhold_verdicts(
        {("claude", "toolkit", "other"): reading}, {"claude": control}, {"t1"}
    )
    verify_equal(kept["claude", "toolkit", "other"], reading)


def test_withhold_verdicts_withholds_a_harness_with_no_control() -> None:
    reading = wv_score.Reading(wv_score.WINS, 0.5, 0.5, flagged=True, note="x")
    kept = wv_score.withhold_verdicts({("claude", "toolkit", "t1"): reading}, {}, {"t1"})
    got = kept["claude", "toolkit", "t1"]
    verify_equal((got.verdict, got.ratio, got.flagged), (wv_score.NO_READING, 0.5, False))


def test_the_gate_evidence_reads_no_reading_for_a_track_with_no_aa_reading() -> None:
    rows = _no_reading_aa("review-pr")
    costs = wv_score.track_costs(rows, wv_score.GATED)
    harnesses = wv_report_gate.harness_arms(DRAFT)
    band = wv_score.band_of(DRAFT)
    controls = wv_report_gate.aa_controls(costs, harnesses, sorted(TASKS["tracks"]), band)
    extra = wv_report_gate.gate_extra(rows, harnesses, SPLITS, band, controls)
    verify_equal(extra.tracks["claude"]["review-pr"].verdict, wv_score.NO_READING)
    verify(extra.tracks["claude"]["triage-pr-comments"].verdict != wv_score.NO_READING)
