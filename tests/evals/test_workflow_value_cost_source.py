"""Tests that a gated cost never comes from a count the run can write (ADR-132 rule 4.2, G3)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from evals.workflow_value import wv_report_cost, wv_report_gate, wv_report_tables, wv_score
from evals.workflow_value.wv_score_gate import cost_tokens, run_writable_cost
from tests.evals.workflow_value_gate_support import DRAFT, TASKS, _complete, _line, _render
from tests.evals.workflow_value_report_support import row as report_row
from tests.evals.workflow_value_score_support import row
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json


def _codex(**over: Json) -> Doc:
    return {**row(harness="codex", tokens=500, provider_tokens=None), **over}


def test_a_codex_row_with_a_provider_count_costs_that_count() -> None:
    verify_equal(cost_tokens(_codex(provider_tokens=420)), 420)
    verify(not run_writable_cost(_codex(provider_tokens=420)))


def test_a_codex_row_with_no_provider_count_has_no_cost_from_the_rollout_files() -> None:
    verify_equal(cost_tokens(_codex()), None)
    verify(run_writable_cost(_codex()))
    verify_equal(cost_tokens(_codex(provider_tokens=True)), None)
    verify_equal(cost_tokens(_codex(provider_tokens="420")), None)


def test_a_claude_row_keeps_its_stream_count_when_no_provider_count_exists() -> None:
    claude = row(harness="claude", tokens=300, provider_tokens=None)
    verify_equal(cost_tokens(claude), 300)
    verify(not run_writable_cost(claude))
    verify_equal(cost_tokens({**claude, "provider_tokens": 250}), 250)


def test_the_track_totals_leave_out_a_run_writable_row_and_count_it_as_missing() -> None:
    cost = wv_score.cost_of([_codex(provider_tokens=100), _codex(rep=2)], "gated")
    verify_equal((cost.tokens_low, cost.missing_usage), (100, 1))


def test_the_report_tables_do_not_price_a_run_writable_row() -> None:
    rows = [report_row(harness="codex", provider_tokens=None, tokens=500)]
    verify_equal(wv_report_cost.total_tokens(rows), 0)
    verify_equal(wv_report_cost.total_tokens([{**rows[0], "provider_tokens": 70}]), 70)
    table = wv_report_tables.task_table(rows, "codex", ["base"])
    verify("n/a" in table and "500" not in table, table)


def test_the_run_state_names_each_scored_row_without_a_provider_count() -> None:
    rows = _complete()
    verify_equal(wv_report_gate.run_state(rows, DRAFT, TASKS).run_writable_cost, ())
    target = next(r for r in rows if r["harness"] == "codex")
    rows = [{**r, "provider_tokens": None} if r["run_id"] == target["run_id"] else r for r in rows]
    state = wv_report_gate.run_state(rows, DRAFT, TASKS)
    verify_equal(state.run_writable_cost, (str(target["run_id"]),))
    line = _line(_render(rows), "Scored rows with no provider token count")
    verify(line.startswith("Scored rows with no provider token count: 1."), line)
    verify(str(target["run_id"]) in line, line)


def test_a_complete_run_with_provider_counts_prints_no_such_line() -> None:
    text = _render(_complete())
    verify("no provider token count" not in text, "a clean run printed the note")
