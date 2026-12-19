"""Tests for the discarded attempts, the token breakdown, and the dollar readings of the report.

Expected values are worked by hand.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import (
    wv_judge,
    wv_report_cells,
    wv_report_gate,
    wv_report_notes,
    wv_report_tables,
    wv_score,
)
from tests.evals.workflow_value_report_rules_support import (
    BAND,
    CFG,
    EXPECTED,
    JUDGE_FAULTS,
    TASKS,
    _complete,
    _render,
    _section,
)
from tests.evals.workflow_value_support import report_row as _run
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import pytest


def test_discarded_attempts_are_listed_with_tokens_and_void_causes() -> None:
    rows = _complete()
    slot = wv_score.expected_slots(CFG, TASKS)[0]
    first = _run(slot, void="setup failed: no sandbox", tokens=700)
    second = _run(slot, void="foreign model: gpt-x", tokens=None, attempt=2)
    third = _run(slot, attempt=3)
    rows = [first, second, third, *rows[1:]]
    text = _render(rows)
    section = _section(text, "## Discarded attempts")
    verify(f"Discarded attempts: 2 of {len(rows)} attempts, 700 tokens." in section, section)
    verify("Attempts by void cause: foreign model x1; setup failed x1." in section, section)
    verify(f"| {slot[0]} | {slot[1]} | {slot[3]} | 2 | 700 |" in section, section)
    verify_equal(
        wv_score.track_costs(rows, "judged")[slot[0], slot[1], slot[3]].tokens_low, 50 * 1000
    )


def test_no_discarded_attempt_gives_one_line_and_no_table() -> None:
    section = _section(_render(_complete()), "## Discarded attempts")
    verify(f"Discarded attempts: 0 of {EXPECTED} attempts, 0 tokens." in section)
    verify("|" not in section)


def test_token_breakdown_sums_each_part_per_harness_and_arm() -> None:
    rows = [
        _run(("claude", "base", "f1", "t1", 1), token_parts={"input": 10, "output": 5}),
        _run(("claude", "base", "f1", "t1", 2), token_parts={"input": 20, "cache_read": 7}),
        _run(("claude", "toolkit", "f1", "t1", 1)),
    ]
    lines = wv_report_tables.parts_table(rows).splitlines()
    verify_equal(
        lines[0], "| Harness | Arm | Scored runs with parts | cache_read | input | output |"
    )
    verify_equal(lines[2], "| claude | base | 2 | 7 | 30 | 5 |")
    verify_equal(len(lines), 3)
    verify_equal(wv_report_tables.parts_table([_run(("claude", "base", "f1", "t1", 1))]), "")


def test_report_holds_the_token_breakdown_section_only_with_parts() -> None:
    rows = _complete()
    verify("## Token breakdown" not in _render(rows))
    rows[0] = {**rows[0], "token_parts": {"input": 4}}
    verify("## Token breakdown" in _render(rows))


def test_dollar_reading_that_differs_from_tokens_is_named() -> None:
    def cell(accepted: int, tokens: int, dollars: float) -> wv_score.TrackCost:
        return wv_score.TrackCost(5, accepted, tokens, tokens, 0, dollars, 0, 0, 0.0)

    costs = {
        ("claude", "base", "t1"): cell(5, 1000, 10.0),
        ("claude", "toolkit", "t1"): cell(5, 1000, 4.0),
        ("claude", "base", "t2"): cell(5, 1000, 10.0),
        ("claude", "toolkit", "t2"): cell(5, 400, 4.0),
    }
    cells = wv_report_cells.cells_of(
        costs,
        {"claude": ["base", "toolkit"]},
        BAND,
        wv_report_cells.Scope(["t1", "t2"], registered=False),
    )
    lines = wv_report_notes.dollar_lines(cells, "claude")
    line = (
        "Dollar reading differs from the token reading on claude / toolkit / t1: "
        "tokens ties (ratio 1.000), dollars wins (ratio 0.400)."
    )
    verify_equal(
        lines,
        [line],
    )
    verify_equal(wv_report_notes.dollar_lines(cells, "codex"), [])


def test_report_prints_the_dollar_line_under_the_track_table() -> None:
    rows = [
        {**r, "cost_usd": 1.0 if r["arm"] != "toolkit" else 0.2}
        if r["harness"] == "claude" and r["track"] == "review-pr"
        else r
        for r in _complete()
    ]
    rows = [
        {**r, "tokens": 1000} if r["arm"] == "toolkit" and r["track"] == "review-pr" else r
        for r in rows
    ]
    text = _render(rows)
    verify("Dollar reading differs from the token reading on claude / toolkit / review-pr:" in text)


def test_validity_table_skips_the_no_deliverable_judge_fault(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(wv_judge, "NO_DELIVERABLE", "gone")
    slot = ("claude", "base", "f1", "t1", 1)

    def faults(fault: str) -> str:
        rows = [_run(slot, judge_fault=fault)]
        table = wv_report_tables.validity_table(rows, wv_report_gate.scored_rows(rows))
        cells = [cell.strip() for cell in table.splitlines()[2].strip("|").split("|")]
        return cells[JUDGE_FAULTS]

    verify_equal(faults("gone"), "0")
    verify_equal(faults("no deliverable"), "1")
