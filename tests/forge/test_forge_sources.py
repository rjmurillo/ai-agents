"""The Forge reads transcripts and hub answers (issue #8535)."""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, cast

import pytest

from scripts.forge.build import build_profile
from scripts.forge.hub import QUERY, hub_call, parse_results
from scripts.forge.measure import halves, measure
from scripts.forge.schema import ForgeError
from scripts.forge.transcripts import (
    collect,
    failure_mode,
    model_label,
    tool_name,
    transcript_paths,
)
from tests.forge.forge_helpers import (
    NEXT,
    OTHER_PICK,
    PICK,
    REVIEW,
    SETTINGS,
    WEEK,
    assistant,
    hub_results,
    hub_rows,
    result,
    write_transcript,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.forge.hub import HubHalves
    from scripts.forge.measure import SessionTally
    from scripts.friction_judge.schema import JsonObject, JsonValue

SOL = "gpt-6.2-sol@high"
MEASURED = "p.is_error = 0 AND p.output_tokens > 0"


def review_sessions(path: Path) -> list[SessionTally]:
    return list(collect([path], WEEK, SETTINGS).tallies[REVIEW].values())


def test_a_repeated_tool_result_counts_once(tmp_path: Path) -> None:
    path = write_transcript(tmp_path, "a", [assistant("a"), result("a"), result("a")])
    expect_equal([one["tool_results"] for one in review_sessions(path)], [1])


def message(usage: JsonObject, *tools: str) -> JsonObject:
    calls: list[JsonValue] = [
        {"type": "tool_use", "id": str(i), "name": name, "input": {}}
        for i, name in enumerate(tools)
    ]
    return {"model": "claude-opus-5-6", "usage": usage, "content": calls}


def test_collect_attributes_calls_errors_and_usage(tmp_path: Path) -> None:
    # A later content block of the same request can report a smaller usage.
    partial = assistant("a", message=message({"input_tokens": 5, "output_tokens": 1}))
    records = [assistant("a"), partial, result("a", error="Exit code 2")]
    path = write_transcript(tmp_path, "a", records)

    seen = collect([path], WEEK, SETTINGS)

    expect_equal(set(seen.tallies), {PICK, REVIEW})
    [one] = seen.tallies[REVIEW].values()
    # One request counts once, at its largest usage. Cache reads never count.
    expect_equal(one["requests"], {"req-a": (40, 52)})
    expect_equal((one["records"], one["complete"], one["tool_results"]), (2, 2, 1))
    expect_equal(dict(one["failure_modes"]), {"nonzero_exit": 1})


@pytest.mark.parametrize(
    "fields",
    [
        {"forkedFrom": {"sessionId": "older"}},
        {"timestamp": "2026-11-30T23:59:59Z"},
        {"timestamp": "2026-12-08T00:00:00Z"},
        {"timestamp": None},
        {"sessionId": ""},
        {"message": "not an object"},
        {"message": {"model": "<synthetic>", "content": []}},
    ],
)
def test_collect_skips_copies_and_records_outside_the_window(
    tmp_path: Path, fields: JsonObject
) -> None:
    path = write_transcript(tmp_path, "a", [assistant("a") | fields])
    expect_equal(collect([path], WEEK, SETTINGS), ({}, 1, 0, 0))


def test_collect_skips_and_counts_eval_sessions(tmp_path: Path) -> None:
    replay = write_transcript(tmp_path, "a", [assistant("a", gitBranch="feat/replay-7")])
    trial = write_transcript(tmp_path, "b", [assistant("b", cwd="/w/trial-3/repo")])
    expect_equal(collect([replay, trial], WEEK, SETTINGS), ({}, 2, 2, 0))


def test_a_record_without_effort_is_counted_and_belongs_to_no_pick(tmp_path: Path) -> None:
    path = write_transcript(tmp_path, "a", [assistant("a", effort=None)])
    seen = collect([path], WEEK, SETTINGS)
    expect_equal((set(seen.tallies), seen.no_effort), ({REVIEW}, 1))
    expect_equal(measure(list(seen.tallies[REVIEW].values()))["completeness"], 0.0)


def test_a_record_without_usage_is_incomplete(tmp_path: Path) -> None:
    path = write_transcript(tmp_path, "a", [assistant("a", message=message({})), assistant("a")])
    expect_equal(measure(review_sessions(path))["completeness"], 0.5)


def test_a_session_starts_at_its_earliest_record(tmp_path: Path) -> None:
    # Session a has the later first line and the earlier start.
    paths = [
        write_transcript(
            tmp_path,
            name,
            [assistant(name, timestamp=f"2026-12-{day}T00:00:00Z") for day in days],
        )
        for name, days in (("a", ("05", "02")), ("b", ("03",)))
    ]
    seen = collect(paths, WEEK, SETTINGS).tallies[REVIEW]
    first, _ = halves(list(seen.values()))
    expect_equal([t["session"] for t in first], ["a"])


def test_collect_drops_names_that_are_not_plain_ids(tmp_path: Path) -> None:
    record = assistant("a", attributionSkill="../../etc", attributionAgent="plugin:reviewer")
    path = write_transcript(tmp_path, "a", [record])
    expect_equal(set(collect([path], WEEK, SETTINGS).tallies), {PICK})


def test_collect_marks_sessions_that_linked_a_pull_request(tmp_path: Path) -> None:
    link: JsonObject = {"type": "pr-link", "sessionId": "a", "timestamp": "2026-12-02T01:00:00Z"}
    first = write_transcript(tmp_path, "a", [assistant("a"), link])
    second = write_transcript(tmp_path, "b", [assistant("b")])
    sessions = collect([first, second], WEEK, SETTINGS).tallies[REVIEW]
    expect_equal(measure(list(sessions.values()))["pr_session_rate"], 0.5)


def test_transcript_paths_reads_subagents_and_skips_old_files(tmp_path: Path) -> None:
    new = write_transcript(tmp_path, "a/subagents/agent-1", [])
    old = write_transcript(tmp_path, "b", [])
    os.utime(new, (1796083200, 1796083200))  # 2026-12-01
    os.utime(old, (1795996800, 1795996800))  # 2026-11-30
    expect_equal(transcript_paths(tmp_path, ["ai-agents"], WEEK), [new])


def test_transcript_paths_refuses_a_root_with_no_project(tmp_path: Path) -> None:
    with pytest.raises(ForgeError, match="no transcript project"):
        transcript_paths(tmp_path, ["ai-agents"], WEEK)


@pytest.mark.parametrize(
    ("error", "mode"),
    [
        ("The tool use was denied: Exit code 1", "denied"),
        ("Command timed out after 2m", "timeout"),
        ("cat: x: No such file or directory", "missing_path"),
        ("Exit code 1", "nonzero_exit"),
        ("Exit code 0", "other"),
        ("", "other"),
    ],
)
def test_failure_mode_is_a_closed_list(error: str, mode: str) -> None:
    expect_equal(failure_mode(error), mode)


def test_tool_name_folds_an_mcp_tool_into_its_server() -> None:
    names = [tool_name("mcp__t3-code__t3_thread_read"), tool_name("Bash")]
    expect_equal(names, ["mcp__t3-code", "Bash"])


@pytest.mark.parametrize("model", ["claude-opus-5-6", "gpt-6.2-sol", "gpt-6"])
def test_a_published_model_id_is_named(model: str) -> None:
    expect_equal(model_label(model), model)


@pytest.mark.parametrize(
    "model",
    [
        "arn:aws:bedrock:us-east-1:123456789012:inference-profile/acme",
        "claude-opus-5-6-acme",
        "gpt-5-acmecorp",
        "gpt-6.2-sol\n",
        "claude-opus-20261231",
        "gpt-6.\u0662",
        "acme-internal",
        "",
    ],
)
def test_any_other_model_id_is_not_named(model: str) -> None:
    expect_equal(model_label(model), "other")


def test_the_model_mix_counts_requests_and_not_content_blocks(tmp_path: Path) -> None:
    other = assistant("a", model="acme-internal", requestId="req-2")
    path = write_transcript(tmp_path, "a", [assistant("a"), assistant("a"), other])
    expect_equal(measure(review_sessions(path))["models"], {"claude-opus-5-6": 0.5, "other": 0.5})


def test_a_private_tool_name_never_reaches_a_profile(tmp_path: Path) -> None:
    tools = ("mcp__acme-payroll__pay", "acme_Tool", "mcp__acme", "Read")
    path = write_transcript(tmp_path, "a", [assistant("a", message=message({}, *tools))])
    built = build_profile(REVIEW, WEEK, review_sessions(path), {})
    if built is None:
        pytest.fail("no profile")
    expect("acme" not in json.dumps(built), "a private tool name was published")
    expect_equal(built["metrics"]["tool_share"], {"Read": 0.25, "mcp__other": 0.25, "other": 0.5})


@pytest.mark.parametrize(
    "clause",
    [
        "ts >= {start:DateTime64(6, 'UTC')} AND ts < {end:DateTime64(6, 'UTC')}",
        "session_id != '' AND concat(model, '@', effort) IN {picks:Array(String)}",
        "PARTITION BY pick ORDER BY first_ts, session_id",
        "if(rank <= intDiv(total, 2), 1, 2)",
        "countIf(p.is_error = 1) AS errors",
        f"countIf({MEASURED}) AS measured",
        f"quantileExactIf(0.5)(p.output_tokens, {MEASURED}) AS output_p50",
        f"quantileExactIf(0.9)(p.output_tokens, {MEASURED}) AS output_p90",
        "input_tokens + output_tokens + cache_write_tokens AS fresh_tokens",
        "sum(fresh_tokens) AS fresh FROM picked GROUP BY pick, session_id",
        "arrayReduce('quantileExact(0.5)', groupUniqArray((p.session_id, l.fresh)).2)",
    ],
)
def test_the_hub_query_keeps_each_rule_of_a_profile(clause: str) -> None:
    # No ClickHouse runs here, so these pin the text that a live run checked.
    expect(clause in " ".join(QUERY.split()), f"the hub query lost: {clause}")


def test_the_hub_call_binds_the_picks_and_the_window() -> None:
    expect_equal(
        hub_call([OTHER_PICK], WEEK)["params"],
        {"picks": [SOL], "start": "2026-12-01 00:00:00", "end": "2026-12-08 00:00:00"},
    )


def answer_of(rows: list[JsonValue]) -> HubHalves:
    answer = parse_results(hub_results(rows), [OTHER_PICK], WEEK)[SOL]
    if answer is None:
        pytest.fail("the hub answer is empty")
    return answer


def test_hub_results_become_metrics() -> None:
    whole = answer_of(hub_rows())["whole"]
    expect_equal((whole["request_error_rate"], whole["completeness"]), (0.01, 1.0))
    expect_equal((whole["output_tokens_p50"], whole["output_tokens_p90"]), (220.0, 580.0))
    expect_equal(whole["fresh_tokens_per_session_p50"], 9000.0)
    expect_equal(whole["tool_share"], None)


def test_hub_requests_without_output_give_no_percentile() -> None:
    rows: list[JsonValue] = [[SOL, half, 1, 4, 0, 0, 0, 0, 7] for half in (0, 1, 2)]
    whole = answer_of(rows)["whole"]
    expect_equal((whole["completeness"], whole["output_tokens_p50"]), (0.0, None))
    expect_equal(whole["fresh_tokens_per_session_p50"], None)


def test_hub_results_for_another_window_are_refused() -> None:
    with pytest.raises(ForgeError, match="another window"):
        parse_results(hub_results(hub_rows(), NEXT), [OTHER_PICK], WEEK)


def test_hub_results_accept_a_silent_pick_and_a_single_session() -> None:
    expect_equal(parse_results(hub_results([]), [OTHER_PICK], WEEK), {SOL: None})
    whole, _, second = hub_rows()
    expect_equal(answer_of([whole, second])["first"]["sessions"], 0)


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"params": {}},
        {**hub_results([]), "result": {"rows": "x"}},
        {**hub_results([]), "result": {"columns": [], "rows": hub_rows()}},
        hub_results([[SOL, 0, "x", 1, 1, 1, 1, 1, 1]]),
        hub_results([[SOL, 0, 1]]),
        hub_results([[]]),
        hub_results([7]),
        hub_results([{"pick": SOL}]),
        hub_results([*hub_rows(), hub_rows()[0]]),
        hub_results([*hub_rows()[:2], [SOL, 2.5, 40, 100, 1, 99, 230, 590, 8900]]),
        hub_results([*hub_rows(), *hub_rows("acme@high")]),
        hub_results([[SOL, 0, 80, 200, 3, 198, 220, 580, 9000], *hub_rows()[1:]]),
        hub_results(hub_rows()[1:2]),
    ],
)
def test_hub_results_refuse_another_shape(data: JsonValue) -> None:
    with pytest.raises(ForgeError):
        parse_results(data, [OTHER_PICK], WEEK)


@pytest.mark.parametrize("count", [float("nan"), float("inf"), -1, 10**400])
@pytest.mark.parametrize("column", [1, 2, 6])
def test_hub_results_refuse_a_number_that_is_no_count(count: float, column: int) -> None:
    *others, last = hub_rows()
    row = cast("list[JsonValue]", last)
    row[column] = count
    with pytest.raises(ForgeError, match="hub answer row is malformed"):
        parse_results(hub_results([*others, row]), [OTHER_PICK], WEEK)
