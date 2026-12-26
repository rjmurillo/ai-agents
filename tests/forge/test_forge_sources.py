"""The Forge reads transcripts and hub answers (issue #8535)."""

from __future__ import annotations

import json
import os
from typing import TYPE_CHECKING, Any

import pytest

from scripts.forge.build import build_profile
from scripts.forge.hub import parse_results
from scripts.forge.measure import measure
from scripts.forge.schema import ForgeError
from scripts.forge.transcripts import (
    collect,
    failure_mode,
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

if TYPE_CHECKING:
    from pathlib import Path


def test_collect_attributes_calls_errors_and_usage(tmp_path: Path) -> None:
    path = write_transcript(
        tmp_path,
        "a",
        [assistant("a"), assistant("a", uuid="same-request"), result("a", error="Exit code 2")],
    )

    tallies = collect([path], WEEK, SETTINGS)

    assert set(tallies) == {PICK, REVIEW}
    one = tallies[REVIEW]["a"]
    # Two content blocks of one request count its usage once. Cache reads never count.
    assert one.requests == {"req-a": (40, 52)}
    assert one.records == one.complete == 2
    assert one.tool_results == 1
    assert one.failure_modes == {"nonzero_exit": 1}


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
    tmp_path: Path, fields: dict[str, Any]
) -> None:
    path = write_transcript(tmp_path, "a", [assistant("a", **fields)])
    assert collect([path], WEEK, SETTINGS) == {}


def test_collect_skips_eval_sessions(tmp_path: Path) -> None:
    replay = write_transcript(tmp_path, "a", [assistant("a", gitBranch="feat/replay-7")])
    trial = write_transcript(tmp_path, "b", [assistant("b", cwd="/w/trial-3/repo")])
    assert collect([replay, trial], WEEK, SETTINGS) == {}


def test_collect_drops_names_that_are_not_plain_ids(tmp_path: Path) -> None:
    record = assistant("a", attributionSkill="../../etc", attributionAgent="plugin:reviewer")
    path = write_transcript(tmp_path, "a", [record])
    assert set(collect([path], WEEK, SETTINGS)) == {PICK}


def test_collect_marks_sessions_that_linked_a_pull_request(tmp_path: Path) -> None:
    link = {"type": "pr-link", "sessionId": "a", "timestamp": "2026-12-02T01:00:00Z"}
    first = write_transcript(tmp_path, "a", [assistant("a"), link])
    second = write_transcript(tmp_path, "b", [assistant("b")])

    sessions = collect([first, second], WEEK, SETTINGS)[REVIEW]

    assert measure(list(sessions.values()))["pr_session_rate"] == 0.5


def test_transcript_paths_reads_subagents_and_skips_old_files(tmp_path: Path) -> None:
    new = write_transcript(tmp_path, "a/subagents/agent-1", [])
    old = write_transcript(tmp_path, "b", [])
    os.utime(new, (1796083200, 1796083200))  # 2026-12-01
    os.utime(old, (1795996800, 1795996800))  # 2026-11-30
    assert transcript_paths(tmp_path, ["ai-agents"], WEEK) == [new]


def test_transcript_paths_refuses_a_root_with_no_project(tmp_path: Path) -> None:
    with pytest.raises(ForgeError, match="no transcript project"):
        transcript_paths(tmp_path, ["ai-agents"], WEEK)


@pytest.mark.parametrize(
    ("error", "mode"),
    [
        ("Command timed out after 2m", "timeout"),
        ("cat: x: No such file or directory", "missing_path"),
        ("Exit code 1", "nonzero_exit"),
        ("Exit code 0", "other"),
        ("", "other"),
    ],
)
def test_failure_mode_is_a_closed_list(error: str, mode: str) -> None:
    assert failure_mode(error) == mode


def test_tool_name_folds_an_mcp_tool_into_its_server() -> None:
    assert tool_name("mcp__t3-code__t3_thread_read") == "mcp__t3-code"
    assert tool_name("Bash") == "Bash"


@pytest.mark.parametrize(
    ("model", "label"),
    [
        ("claude-opus-5-6", "claude-opus-5-6"),
        ("gpt-6.2-sol", "gpt-6.2-sol"),
        ("arn:aws:bedrock:us-east-1:123456789012:inference-profile/acme", "other"),
        ("claude-opus-5-6-acme", "other"),
        ("acme-internal", "other"),
        ("", "other"),
    ],
)
def test_only_a_published_model_id_is_named(tmp_path: Path, model: str, label: str) -> None:
    record = assistant("a")
    record["message"]["model"] = model
    path = write_transcript(tmp_path, "a", [record])
    sessions = list(collect([path], WEEK, SETTINGS)[REVIEW].values())
    assert measure(sessions)["models"] == {label: 1.0}


def test_a_private_tool_name_never_reaches_a_profile(tmp_path: Path) -> None:
    calls = [
        {"type": "tool_use", "id": str(i), "name": name, "input": {}}
        for i, name in enumerate(["mcp__acme-payroll__pay", "acme_Tool", "mcp__acme", "Read"])
    ]
    record = assistant("a")
    record["message"]["content"] = calls
    path = write_transcript(tmp_path, "a", [record])

    sessions = list(collect([path], WEEK, SETTINGS)[REVIEW].values())
    built = build_profile(REVIEW, WEEK, sessions, {})

    assert built is not None
    assert "acme" not in json.dumps(built)
    assert built["metrics"]["tool_share"] == {"Read": 0.25, "mcp__other": 0.25, "other": 0.5}


def test_hub_results_become_metrics() -> None:
    parsed = parse_results(hub_results(hub_rows()), [OTHER_PICK], WEEK)
    whole = parsed["gpt-6.2-sol@high"]["whole"]
    assert whole["request_error_rate"] == 0.01
    assert whole["completeness"] == 1.0
    assert whole["tool_share"] is None


def test_hub_results_for_another_window_are_refused() -> None:
    with pytest.raises(ForgeError, match="another window"):
        parse_results(hub_results(hub_rows(), NEXT), [OTHER_PICK], WEEK)


def test_hub_results_accept_a_silent_pick_and_a_single_session() -> None:
    assert parse_results(hub_results([]), [OTHER_PICK], WEEK) == {}
    rows = [row for row in hub_rows() if row[1] != 1]
    parsed = parse_results(hub_results(rows), [OTHER_PICK], WEEK)
    assert parsed["gpt-6.2-sol@high"]["first"]["sessions"] == 0


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"params": {}},
        {**hub_results([]), "result": {"rows": "x"}},
        {**hub_results([]), "result": {"columns": ["pick"], "rows": hub_rows()}},
        hub_results([["gpt-6.2-sol@high", 0, "x", 1, 1, 1, 1, 1]]),
        hub_results([["gpt-6.2-sol@high", 0, 1]]),
        hub_results([hub_rows()[1]]),
    ],
)
def test_hub_results_refuse_another_shape(data: object) -> None:
    with pytest.raises(ForgeError):
        parse_results(data, [OTHER_PICK], WEEK)
