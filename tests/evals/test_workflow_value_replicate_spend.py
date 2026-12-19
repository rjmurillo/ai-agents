"""Tests for the spend section of the replication summary."""

from __future__ import annotations

from evals.workflow_value.wv_report_cost import spend_lines
from tests.evals.workflow_value_replicate_support import FREEZE_2, make_run, rows_of
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal


def _spend(first: list, second: list) -> str:
    return "\n".join(spend_lines([make_run("run 1", first), make_run("run 2", second, FREEZE_2)]))


def _row_of(text: str, start: str) -> list[str]:
    line = next(line for line in text.splitlines() if line.startswith(start))
    return [cell.strip() for cell in line.strip("|").split("|")]


def _no_dollars(rows: list, harness: str) -> list:
    return [{**r, "cost_usd": None} if r["harness"] == harness else r for r in rows]


def test_a_harness_with_no_cost_says_the_cli_gave_none() -> None:
    lines = _spend(rows_of(codex_cost=False), rows_of())
    verify_equal(_row_of(lines, "| run 1 | codex")[4], "not given by the CLI")
    verify_equal(_row_of(lines, "| run 1 | claude")[4], "$3.00")
    verify_equal(_row_of(lines, "| run 2 | codex")[4], "$3.00")


def test_the_total_names_what_the_dollars_cover_when_a_harness_has_none() -> None:
    lines = _spend(rows_of(codex_cost=False), rows_of())
    covered = "$3.00 (claude only; codex not given by the CLI)"
    verify(f"Total, run 1: 6 attempts, 5,000 tokens, {covered}." in lines, lines)
    verify("Total, run 2: 6 attempts, 5,000 tokens, $6.00." in lines, lines)


def test_no_dollar_figure_on_any_row_prints_not_given_for_the_total() -> None:
    rows = _no_dollars(_no_dollars(rows_of(), "codex"), "claude")
    lines = _spend(rows, rows_of())
    verify("Total, run 1: 6 attempts, 5,000 tokens, not given by the CLI." in lines, lines)


def test_a_harness_with_figures_on_some_rows_says_how_many() -> None:
    rows = rows_of()
    rows[3] = {**rows[3], "cost_usd": None}
    lines = _spend(rows, rows_of())
    verify_equal(_row_of(lines, "| run 1 | codex")[4], "$2.00 (2 of 3 rows have a figure)")
    covered = "$5.00 (claude, codex 2 of 3 rows only)"
    verify(f"Total, run 1: 6 attempts, 5,000 tokens, {covered}." in lines, lines)


def test_a_partial_harness_and_a_missing_harness_are_both_named() -> None:
    rows = _no_dollars(rows_of(), "codex")
    rows[0] = {**rows[0], "cost_usd": None}
    lines = _spend(rows, rows_of())
    covered = "$2.00 (claude 2 of 3 rows only; codex not given by the CLI)"
    verify(f"Total, run 1: 6 attempts, 5,000 tokens, {covered}." in lines, lines)


def test_the_counts_say_they_include_void_rows_and_give_the_void_count_per_run() -> None:
    rows = rows_of()
    rows[1] = {**rows[1], "void": "crash"}
    lines = _spend(rows, rows_of())
    base = (
        "Attempts and tokens count all rows, void attempts included. Void rows, run 1: 1, run 2: 0."
    )
    verify(base in lines, lines)


def test_the_multiple_of_tokens_has_two_decimals() -> None:
    lines = _spend(rows_of(toolkit=500), rows_of(toolkit=1000))
    verify("Tokens of run 2 over tokens of run 1: 1.20." in lines)
