"""Factory router joins require explicit evidence for every attributed outcome."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING, TypedDict, Unpack, cast

if TYPE_CHECKING:
    from scripts.factory.router_types import (
        Attempt,
        AttributedPR,
        Capture,
        HeadReceipts,
        HubRow,
        PullLink,
        PullRequest,
        Run,
        RunTiming,
    )

import pytest

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT, Json
from scripts.factory.loop_ledger import parse_record, render_cycle_comment, validate_cycle_record
from scripts.factory.router_capture import (
    EARLIER_RUNS,
    head_receipts,
    merge_receipt,
    pull_links,
    route,
    task_class,
)
from scripts.factory.router_hub import hub_queries
from scripts.factory.router_report import dataset, terminal_prs
from tests.factory.factory_helpers import check_equal, check_true, record

BEFORE = "2026-12-19T08:00:00.000Z"
START = "2026-12-18T06:00:00.000Z"
LINKED = "2026-12-18T06:01:00.000Z"
END = "2026-12-18T06:02:00.000Z"
CLOSED = "2026-12-18T06:03:00.000Z"
RUN_ID = "run:thread:example:ordinal:1"
HEAD = "a" * 40


class _RunOverrides(TypedDict, total=False):
    run_id: str
    thread_id: str
    started_at: str
    completed_at: str
    status: str
    failure: str
    head_receipts: HeadReceipts
    links: list[PullLink]


def _run(**overrides: Unpack[_RunOverrides]) -> Run:
    run: Run = {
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
        "head_receipts": {"merges": {"123": HEAD}},
        "links": [
            {
                "number": 123,
                "source": "created",
                "linkedAt": LINKED,
                "snapshot": {"mergedAt": CLOSED, "closedAt": CLOSED},
            }
        ],
    }
    return cast("Run", {**run, **overrides})


def _github() -> PullRequest:
    return {
        "number": 123,
        "state": "merged",
        "head_sha": HEAD,
        "head_branch": "fix/example",
        "checks": {"passed": 12, "pending": 0, "failed": 0, "incomplete": False},
    }


class _AttemptOverrides(TypedDict, total=False):
    overlaps: bool
    started: str
    session: str


def _attempt(**overrides: Unpack[_AttemptOverrides]) -> Attempt:
    attempt: Attempt = {
        "run_id": RUN_ID,
        "attempt_id": "attempt",
        "provider": "codex",
        "session": "private-native-id",
        "started": START,
        "ended": END,
        "overlaps": False,
        "shared": False,
    }
    return cast("Attempt", {**attempt, **overrides})


def _capture(runs: list[Run], attempts: list[Attempt]) -> Capture:
    return {
        "since": START,
        "before": BEFORE,
        "project_id": "example",
        "runs": runs,
        "attempts": attempts,
        "earlier_runs": [],
    }


def test_report_keeps_spend_and_checks_at_the_attributed_head() -> None:
    [row] = dataset(
        _capture([_run()], [_attempt()]),
        [_github()],
        [(0, 2, 2, 100, 50, 20, 30, 10, 0, ["example-model"], ["high"])],
    )
    check_equal(row["outcome"], "merged")
    check_equal(cast("AttributedPR", row["pr"])["head_sha"], HEAD)
    check_equal(row["input_tokens"], 100)
    check_equal(row["hub_coverage"], "all_started_attempts_matched")
    check_equal(row["cost_usd"], None)
    check_true("router evidence", holds="private-native-id" not in str(row))


def test_later_run_before_merge_leaves_the_outcome_unattributed() -> None:
    second = _run(run_id="second", started_at=END, completed_at=CLOSED)
    check_equal(terminal_prs([_run(), second], {123: _github()}, BEFORE), {})


def test_pr_link_cannot_attribute_a_different_head() -> None:
    check_equal(
        terminal_prs([_run(head_receipts={"merges": {"123": "b" * 40}})], {123: _github()}, BEFORE),
        {},
    )


def test_overlapping_run_before_link_leaves_the_outcome_unattributed() -> None:
    second = _run(run_id="second", started_at=START, completed_at=CLOSED, links=[])
    check_equal(terminal_prs([_run(), second], {123: _github()}, BEFORE), {})


def test_pre_window_run_only_participates_in_competition() -> None:
    capture = _capture([_run()], [])
    with closing(sqlite3.connect(":memory:")) as database:
        database.row_factory = sqlite3.Row
        database.execute(
            "CREATE TABLE orchestration_v2_projection_threads (thread_id, project_id, deleted_at)"
        )
        database.execute(
            "CREATE TABLE orchestration_v2_projection_runs "
            "(run_id, thread_id, requested_at, completed_at, payload_json)"
        )
        database.execute(
            "INSERT INTO orchestration_v2_projection_threads VALUES ('example', 'example', NULL)"
        )
        earlier = "2026-12-18T05:59:00.000Z"
        before_runs = [
            ("earlier-run", "example", earlier, CLOSED, json.dumps({"startedAt": earlier})),
            ("already-ended", "example", earlier, START, json.dumps({"startedAt": earlier})),
        ]
        database.executemany(
            "INSERT INTO orchestration_v2_projection_runs VALUES (?, ?, ?, ?, ?)", before_runs
        )
        rows = database.execute(
            EARLIER_RUNS, {"project": "example", "since": START, "before": BEFORE}
        )
        capture["earlier_runs"] = [cast("RunTiming", dict(row)) for row in rows]
    check_equal([run["run_id"] for run in capture["earlier_runs"]], ["earlier-run"])
    [row] = dataset(capture, [_github()], [])
    check_equal(row["run_id"], RUN_ID)
    check_equal(row["outcome"], None)


def test_merge_receipts_require_the_immediate_matching_pr_result() -> None:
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
                    "host": "github.com",
                    "repository": "rjmurillo/ai-agents",
                },
            }
            database.execute(
                "INSERT INTO orchestration_v2_projection_turn_items VALUES (?, ?, ?, ?, ?)",
                (RUN_ID, LINKED, "completed", "dynamic_tool", json.dumps(payload)),
            )
        database.execute(
            "INSERT INTO orchestration_v2_projection_turn_items VALUES (?, ?, ?, ?, ?)",
            (
                RUN_ID,
                LINKED,
                "completed",
                "command_execution",
                json.dumps({"input": "git -C repo commit && git rev-parse HEAD", "output": HEAD}),
            ),
        )
        check_equal(head_receipts(database, _run(), BEFORE), {"merges": {"123": HEAD}})


def test_merge_receipt_must_come_from_github() -> None:
    check_equal(
        merge_receipt(
            {"number": 123, "expectedHeadSha": HEAD},
            {
                "host": "example.com",
                "repository": "rjmurillo/ai-agents",
                "number": 123,
                "state": "merged",
            },
        ),
        None,
    )


def test_billing_cancellation_is_a_provider_failure() -> None:
    [row] = dataset(
        _capture([_run(status="cancelled", failure="billing")], []),
        [],
        [],
    )
    check_equal((row["outcome"], row["outcome_evidence"]), ("failed", "provider_billing"))


def test_duplicate_files_do_not_inflate_spend() -> None:
    [row] = dataset(
        _capture([_run()], [_attempt()]),
        [],
        [(0, 2, 1, 100, 50, 20, 30, 10, 0, ["example-model"], ["high"])],
    )
    check_equal(row["hub_coverage"], "duplicate_request_files")
    check_equal(row["input_tokens"], None)
    check_equal(row["outcome"], None)


def test_rejects_hub_results_from_ineligible_or_conflicting_windows() -> None:
    capture = _capture([_run()], [_attempt(overlaps=True)])
    result: HubRow = (0, 2, 2, 100, 50, 20, 30, 10, 0, ["example-model"], ["high"])
    with pytest.raises(ValueError, match="ineligible window 0"):
        dataset(capture, [], [result])
    capture["attempts"] = [_attempt()]
    conflicting: HubRow = (0, 2, 2, 200, *result[4:])
    with pytest.raises(ValueError, match="disagree for window 0"):
        dataset(capture, [], [result, conflicting])
    [row] = dataset(capture, [], [result, result])
    check_equal(row["input_tokens"], 100)


def test_imported_t3_ids_do_not_expose_native_sessions() -> None:
    thread = "import:codex:private-native-id"
    run = _run(thread_id=thread, run_id="run:thread:import%3Acodex%3Aprivate-native-id:ordinal:1")
    [row] = dataset(_capture([run], []), [], [])
    check_true("router evidence", holds=str(row["thread_id"]).startswith("import-sha256:"))
    check_true("router evidence", holds=str(row["run_id"]).startswith("import-sha256:"))
    check_true("router evidence", holds="private-native-id" not in str(row))


def test_hub_params_keep_session_and_window_aligned() -> None:
    early = "2026-12-17T06:00:00.000Z"
    [call] = hub_queries(
        _capture(
            [],
            [
                _attempt(),
                _attempt(started=early, session="private-earlier-id"),
                _attempt(overlaps=True),
            ],
        )
    )
    params = call["params"]
    check_equal(params["sessions"], ["private-native-id", "private-earlier-id"])
    check_equal(params["starts"], [START, early])
    check_equal(params["ids"], [0, 1])
    check_equal(params["lo"], "2026-12-17 06:00:00.000")
    check_true("UTC low bound", holds="{lo:DateTime64(6, 'UTC')}" in call["query"])
    check_true("UTC high bound", holds="{hi:DateTime64(6, 'UTC')}" in call["query"])


def test_model_effort_and_roles_use_explicit_settings() -> None:
    check_equal(
        route('{"model":"m","options":[{"id":"reasoningEffort","value":"high"}]}'), ("m", "high")
    )
    check_equal(route('{"model":"m"}'), ("m", None))
    check_equal(task_class("Evaluate fiction judge prompts", None), "other")
    check_equal(task_class("Generic title", "Friction judge cycle"), "judge")
    check_equal(task_class("Verify the orchestrator: route choice", None), "orchestrator")


def test_incomplete_links_do_not_abort_capture() -> None:
    payload = json.dumps([{"host": "github.com", "repository": None}, {"number": 123}])
    check_equal(pull_links(payload, BEFORE), [])


def test_cycle_outcome_accepts_a_t3_run_id_and_preserves_it_in_the_ledger() -> None:
    blueprint = load_blueprint(DEFAULT_BLUEPRINT)
    entry = record(1, "no-pr")
    entry["t3_run_id"] = RUN_ID
    marker = blueprint["config"]["cycle_marker"]
    check_equal(validate_cycle_record(cast("Json", entry), blueprint["types"]), [])
    check_equal(parse_record(render_cycle_comment(entry, marker), marker), entry)
