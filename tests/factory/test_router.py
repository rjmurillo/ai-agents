"""Factory router joins require explicit evidence for every attributed outcome."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.factory.loop_ledger import parse_record, render_cycle_comment, validate_cycle_record
from scripts.factory.router_capture import head_receipts, route, task_class
from scripts.factory.router_hub import hub_queries
from scripts.factory.router_report import dataset, terminal_prs
from tests.factory.factory_helpers import record

BEFORE = "2026-12-19T08:00:00.000Z"
START = "2026-12-18T06:00:00.000Z"
LINKED = "2026-12-18T06:01:00.000Z"
END = "2026-12-18T06:02:00.000Z"
CLOSED = "2026-12-18T06:03:00.000Z"
RUN_ID = "run:thread:example:ordinal:1"
HEAD = "a" * 40


def _run(**overrides):
    return {
        "thread_id": "example",
        "run_id": RUN_ID,
        "ordinal": 1,
        "task_class": "worker",
        "provider": "codex",
        "provider_instance_id": "codex",
        "model": "example-model",
        "effort": "high",
        "status": "completed",
        "requested_at": START,
        "started_at": START,
        "completed_at": END,
        "branch": "fix/example",
        "failure": None,
        "delivery": False,
        "head_receipts": {"commits": [HEAD]},
        "links": [
            {
                "number": 123,
                "source": "created",
                "linkedAt": LINKED,
                "snapshot": {"mergedAt": CLOSED, "closedAt": CLOSED},
            }
        ],
        **overrides,
    }


def _github():
    return {
        "number": 123,
        "state": "merged",
        "head_sha": HEAD,
        "head_branch": "fix/example",
        "checks": {"passed": 12, "pending": 0, "failed": 0, "incomplete": False},
    }


def _attempt(**overrides):
    return {
        "run_id": RUN_ID,
        "attempt_id": "attempt",
        "provider": "codex",
        "session": "private-native-id",
        "started": START,
        "ended": END,
        "overlaps": False,
        **overrides,
    }


def test_report_keeps_spend_and_checks_at_the_attributed_head():
    [row] = dataset(
        {"runs": [_run()], "attempts": [_attempt()], "before": BEFORE},
        [_github()],
        [[0, 2, 2, 100, 50, 20, 30, 10, 0, ["example-model"], ["high"]]],
    )
    assert row["outcome"] == "merged"
    assert row["pr"]["head_sha"] == HEAD
    assert row["input_tokens"] == 100
    assert row["hub_coverage"] == "all_started_attempts_matched"
    assert row["cost_usd"] is None
    assert "private-native-id" not in str(row)


def test_later_run_before_merge_leaves_the_outcome_unattributed():
    second = _run(run_id="second", started_at=END, completed_at=CLOSED)
    assert terminal_prs([_run(), second], {123: _github()}, BEFORE) == {}


def test_pr_link_cannot_attribute_a_different_head():
    assert (
        terminal_prs([_run(head_receipts={"commits": ["b" * 40]})], {123: _github()}, BEFORE) == {}
    )


def test_overlapping_run_before_link_leaves_the_outcome_unattributed():
    second = _run(run_id="second", started_at=START, completed_at=CLOSED, links=[])
    assert terminal_prs([_run(), second], {123: _github()}, BEFORE) == {}


def test_merge_receipts_require_the_immediate_matching_pr_result():
    with closing(sqlite3.connect(":memory:")) as database:
        database.execute(
            "CREATE TABLE orchestration_v2_projection_turn_items "
            "(run_id, updated_at, status, type, payload_json)"
        )
        for supplied_args, merged_number in [
            ({"number": 123}, 123),
            ({"number": 124, "auto": True}, 124),
            ({"number": 125, "stack": True}, 125),
            ({"number": 126}, 127),
        ]:
            payload = {
                "toolName": "t3-code.pull_request_merge",
                "input": {"expectedHeadSha": HEAD, **supplied_args},
                "output": {
                    "state": "merged",
                    "number": merged_number,
                    "repository": "rjmurillo/ai-agents",
                },
            }
            database.execute(
                "INSERT INTO orchestration_v2_projection_turn_items VALUES (?, ?, ?, ?, ?)",
                (RUN_ID, LINKED, "completed", "dynamic_tool", json.dumps(payload)),
            )
        assert head_receipts(database, _run(), BEFORE) == {"merges": {"123": HEAD}, "commits": []}


def test_billing_cancellation_is_a_provider_failure():
    [row] = dataset(
        {"runs": [_run(status="cancelled", failure="billing")], "attempts": [], "before": BEFORE},
        [],
        [],
    )
    assert (row["outcome"], row["outcome_evidence"]) == ("failed", "provider_billing")


def test_duplicate_files_do_not_inflate_spend():
    [row] = dataset(
        {"runs": [_run()], "attempts": [_attempt()], "before": BEFORE},
        [],
        [[0, 2, 1, 100, 50, 20, 30, 10, 0, ["example-model"], ["high"]]],
    )
    assert row["hub_coverage"] == "duplicate_request_files"
    assert row["input_tokens"] is None
    assert row["outcome"] is None


def test_rejects_hub_results_from_ineligible_or_conflicting_windows():
    capture = {"runs": [_run()], "attempts": [_attempt(overlaps=True)], "before": BEFORE}
    result = [0, 2, 2, 100, 50, 20, 30, 10, 0, ["example-model"], ["high"]]
    with pytest.raises(ValueError, match="ineligible window 0"):
        dataset(capture, [], [result])
    capture["attempts"] = [_attempt()]
    conflicting = [*result]
    conflicting[3] = 200
    with pytest.raises(ValueError, match="disagree for window 0"):
        dataset(capture, [], [result, conflicting])
    [row] = dataset(capture, [], [result, result])
    assert row["input_tokens"] == 100


def test_imported_t3_ids_do_not_expose_native_sessions():
    thread = "import:codex:private-native-id"
    run = _run(thread_id=thread, run_id="run:thread:import%3Acodex%3Aprivate-native-id:ordinal:1")
    [row] = dataset({"runs": [run], "attempts": [], "before": BEFORE}, [], [])
    assert row["thread_id"].startswith("import-sha256:")
    assert row["run_id"].startswith("import-sha256:")
    assert "private-native-id" not in str(row)


def test_hub_params_keep_session_and_window_aligned():
    early = "2026-12-17T06:00:00.000Z"
    [call] = hub_queries(
        {
            "before": BEFORE,
            "attempts": [
                _attempt(),
                _attempt(started=early, session="private-earlier-id"),
                _attempt(overlaps=True),
            ],
        }
    )
    assert call["params"]["sessions"] == ["private-native-id", "private-earlier-id"]
    assert call["params"]["starts"] == [START, early]
    assert call["params"]["ids"] == [0, 1]
    assert call["params"]["lo"] == "2026-12-17 06:00:00.000"


def test_model_effort_and_roles_use_explicit_settings():
    assert route('{"model":"m","options":[{"id":"reasoningEffort","value":"high"}]}') == (
        "m",
        "high",
    )
    assert route('{"model":"m"}') == ("m", None)
    assert task_class("Evaluate fiction judge prompts", None) == "other"
    assert task_class("Generic title", "Friction judge cycle") == "judge"


def test_cycle_outcome_accepts_a_t3_run_id_and_preserves_it_in_the_ledger():
    blueprint = load_blueprint(DEFAULT_BLUEPRINT)
    entry = record(1, "no-pr")
    entry["t3_run_id"] = RUN_ID
    marker = blueprint["config"]["cycle_marker"]
    assert not validate_cycle_record(entry, blueprint["types"])
    assert parse_record(render_cycle_comment(entry, marker), marker) == entry
