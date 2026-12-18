"""Tests for ADR-132 rule 2 in the replication summary: gated counts, advisory column, cost only."""

from __future__ import annotations

from evals.workflow_value import wv_report_cells
from evals.workflow_value.wv_replicate_tables import accepted_lines
from tests.evals.test_workflow_value_replicate import _render, _row_of
from tests.evals.workflow_value_replicate_support import make_run, rows_of
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

ADVISORY = "Advisory: not part of the gated signal"


def _judge_off(rows: list) -> list:
    """Fail the judge on the toolkit rows of the codex harness. The checks still pass.

    Returns:
        The rows, with the toolkit rows of the codex harness judged off.
    """
    return [
        {**r, "accepted": False, "gated": True}
        if r["harness"] == "codex" and r["arm"] == "toolkit"
        else r
        for r in rows
    ]


def test_the_accepted_table_gives_the_gated_count_and_the_judged_count() -> None:
    runs = [make_run("run 1", rows_of()), make_run("run 2", _judge_off(rows_of()), "b" * 40)]
    text = "\n".join(accepted_lines(runs))
    verify("Gated accepted of scored, run 1" in text, text)
    verify_equal(
        _row_of(text, "| codex | toolkit |")[2:], ["1 of 1 (judged 1)", "1 of 1 (judged 0)"]
    )


def test_the_replication_table_prints_the_judged_verdict_under_the_advisory_label() -> None:
    text = _render(rows_of(), _judge_off(rows_of()))
    header = next(x for x in text.splitlines() if x.startswith("| Harness | Track |"))
    verify(f"{ADVISORY}, judged verdict, run 1" in header, header)
    verify(f"{ADVISORY}, judged verdict, run 2" in header, header)
    cells = _row_of(text, "| codex | t1 |")
    verify_equal(cells[3], "wins")
    verify_equal(cells[5], "wins")
    verify_equal(cells[7], "wins")
    verify(cells[8] != "wins", str(cells))


def test_the_accepted_section_says_where_the_verdict_compares_cost_only() -> None:
    text = _render(rows_of(), rows_of())
    verify("In run 1, gated acceptance is 100 percent in every arm on 2 of 2" in text, text)
    verify("compares cost only" in text, text)


def test_no_cost_only_sentence_when_a_gated_run_fails() -> None:
    failed = [
        {**r, "accepted": False, "gated": False} if r["arm"] == "toolkit" else r for r in rows_of()
    ]
    text = _render(failed, failed)
    verify("compares cost only" not in text, text)
    verify_equal(wv_report_cells.ADVISORY_LABEL, ADVISORY)
