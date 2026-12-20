"""Tests for the per-task, routing, validity, and CSV tables of wv_report_tables.py.

Expected values are worked by hand.
"""

from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING

from evals.workflow_value import wv_report_gate as wg
from evals.workflow_value import wv_report_tables as wt
from tests.evals.workflow_value_report_support import SOL, SONNET, body, row
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc


def _task_rows() -> list[Doc]:
    return [
        row(rep=1, tokens=100, elapsed_s=10.0, rework_items=1, accepted=True),
        row(rep=2, tokens=300, elapsed_s=20.0, rework_items=2, accepted=False),
        row(arm="toolkit", rep=1, started_skills=["s1", "s2"], tokens=None, elapsed_s=None),
        row(arm="toolkit", rep=2, started_skills=["s1", "s2"], tokens=None, elapsed_s=None),
        row(arm="aa", tokens=9),
        row(harness="codex", tokens=7),
    ]


def test_task_table_aggregates_repetitions_by_hand():
    text = wt.task_table(wg.scored_rows(_task_rows()), "claude", ["base", "toolkit"])
    data = body(text)
    verify_equal(
        data[0], ["t1", "f1", "base", "none x2", "1 of 2", "200", "15", "3", "NOT MEASURED"]
    )
    verify_equal(
        data[1],
        [
            "t1",
            "f1",
            "toolkit",
            "s1+s2 x2",
            "2 of 2",
            "n/a",
            "n/a",
            "0",
            "NOT MEASURED",
        ],
    )
    verify_equal(len(data), 2)  # aa arm and codex rows stay out
    verify("Human correction minutes" in text.splitlines()[0])


def test_task_table_skips_arm_without_runs_and_empty_input():
    data = body(wt.task_table(wg.scored_rows(_task_rows()), "claude", ["lean", "base"]))
    verify_equal([r[2] for r in data], ["base"])
    verify_equal(body(wt.task_table([], "claude", ["base"])), [])


def test_task_table_scores_last_attempt_only():
    rows = [
        row(attempt=1, void="foreign model", accepted=False, tokens=999),
        row(attempt=2, tokens=40),
    ]
    data = body(wt.task_table(wg.scored_rows(rows), "claude", ["base"]))
    verify_equal(data[0][4:6], ["1 of 1", "40"])


def test_routing_table_counts_skills_references_and_refused_calls():
    rows = [
        row(
            arm="toolkit", rep=1, started_skills=["babysit-pr"], track="babysit-pr",
            references=["ref.md", "ref.md", "other.md"],
            skill_calls=[{"skill": "babysit-pr", "ok": True}, {"skill": "x", "ok": False}],
        ),
        row(arm="toolkit", rep=2, started_skills=["babysit-pr"], track="babysit-pr",
            references=["ref.md"]),
        row(arm="toolkit", rep=3, track="babysit-pr", accepted=False),
        row(arm="base", track="babysit-pr"),
        row(arm="toolkit", track="other", started_skills=["zzz"]),
    ]  # fmt: skip
    data = body(wt.routing_table(wg.scored_rows(rows), "babysit-pr"))
    verify_equal(
        data,
        [
            ["claude", "base", "1", "0", "none", "none", "0", "1"],
            ["claude", "toolkit", "3", "2", "babysit-pr x2", "ref.md x3, other.md x1", "1", "2"],
        ],
    )


def test_routing_table_no_rows_for_track():
    verify_equal(body(wt.routing_table(wg.scored_rows([row()]), "babysit-pr")), [])


def test_validity_table_counts_attempts_voids_and_faults():
    rows = [
        row(attempt=1, void="foreign model", served_models=[SOL]),
        row(attempt=2, served_models=[SONNET], judge_fault="bad json", unsupported_calls=2),
        row(rep=2, timed_out=True, judge_fault="no deliverable"),
        row(rep=3, isolation_hit=True, void="setup failed", served_models=[]),
        row(arm="toolkit"),
    ]
    data = body(wt.validity_table(rows, wg.scored_rows(rows)))
    # base: 4 attempts, 2 void; 3 scored (rep 1, 2, 3); rep 3 is still void
    verify_equal(data[0], [
        "claude", "base", "4", "2", "3", "1", "1", "1", SONNET, "1", "2", "no provider count", "0",
    ])  # fmt: skip
    verify_equal(
        data[1][:11], ["claude", "toolkit", "1", "0", "1", "0", "0", "0", SONNET, "0", "0"]
    )


def test_validity_table_no_served_models_recorded():
    data = body(wt.validity_table([row(served_models=[])], wg.scored_rows([row(served_models=[])])))
    verify_equal(data[0][8], "none recorded")


def test_csv_one_line_per_attempt_including_void_with_header():
    rows = [
        row(attempt=2, run_id="b2", void=None),
        row(attempt=1, run_id="b1", void="foreign model", accepted=False, judge=None,
            checks={"a": False, "b": True, "c": False}),
        row(arm="toolkit", run_id="t1", started_skills=["s1", "s2"], references=["r.md"],
            judge={"r1": True, "r2": False}, served_models=["m1", "m2"]),
    ]  # fmt: skip
    text = wt.csv_text(rows)
    verify_equal(text.splitlines()[0], ",".join(wt.CSV_FIELDS))
    parsed = list(csv.DictReader(io.StringIO(text)))
    verify_equal(len(parsed), 3)
    verify_equal(
        [p["run_id"] for p in parsed],
        [
            "b1",
            "b2",
            "t1",
        ],
    )  # base before toolkit; attempt 1 first
    void, clean, toolkit = parsed
    verify_equal((void["void"], void["accepted"]), ("foreign model", "False"))
    verify_equal((void["failed_checks"], void["failed_rubric_items"]), ("a c", ""))
    verify_equal(clean["void"], "")
    verify_equal(
        (toolkit["skill_started"], toolkit["skills"], toolkit["references"]),
        (
            "yes",
            "s1 s2",
            "r.md",
        ),
    )
    verify_equal((toolkit["failed_rubric_items"], toolkit["served_models"]), ("r2", "m1 m2"))
    verify_equal(clean["skill_started"], "no")
    verify(all(p["human_correction_minutes"] == "NOT MEASURED" for p in parsed))


def test_csv_empty_rows_is_header_only():
    verify_equal(wt.csv_text([]), ",".join(wt.CSV_FIELDS) + "\n")


def test_provider_cell_counts_runs_that_agree_with_the_provider_log():
    scored = [
        row(tokens=100, provider_tokens=100),
        row(tokens=100, provider_tokens=140),
        row(tokens=100),
        row(tokens=None, provider_tokens=0),
    ]
    verify_equal(wt.provider_cell(scored), "1 of 3")
    verify_equal(wt.provider_cell([row(), row(provider_tokens=None)]), "no provider count")
    verify_equal(wt.provider_cell([]), "no provider count")


def test_validity_table_counts_runs_with_subagent_threads():
    rows = [row(threads=3, provider_tokens=1000), row(rep=2, threads=1), row(rep=3)]
    data = body(wt.validity_table(rows, wg.scored_rows(rows)))
    verify_equal(data[0][-2:], ["1 of 1", "1"])
