"""Tests for the worker effort test: the assignment, its record in T3, and the report."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.factory import effort_test
from scripts.factory.dispatcher_state import CONFIG_PATHS
from scripts.factory.effort_test_config import Route, lane_key, read_test
from scripts.factory.effort_test_lanes import Lane, Mark, find_mark, read_lanes
from scripts.factory.effort_test_report import arm as count_arm
from scripts.factory.effort_test_report import read_usage, render, sort_lanes, usage_call, verdict
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from collections.abc import Callable

FACTORY = effort_test.ROUTER_FOLDER.parent
TEST = read_test(effort_test.ROUTER_FOLDER)
HIGH = ("claude-opus-5-6", "high")
MEDIUM = ("claude-opus-5-6", "medium")
COLUMNS = ["session_id", "model", "requests", "input", "output", "cache_read", "cache_write"]


def _key(effort: str, start: int = 0) -> str:
    return next(k for n in range(start, 999) if TEST.arm_for(k := f"issue-{n}") == effort)


def _lane(effort: str, *states: str, routes: tuple = (), sessions: tuple = (), **has: int) -> Lane:
    mark = Mark(TEST.id, effort, None, _key(effort))
    prs = frozenset(has.values())
    return Lane("2027-01-02T00:00:00.000Z", mark, routes, sessions, states, prs)


def _verdict(high: list[Lane], medium: list[Lane]) -> str:
    return verdict(
        count_arm("high", high, TEST.model, {}), count_arm("medium", medium, TEST.model, {}), TEST
    )


# The assignment


def test_the_assignment_needs_only_the_key_and_is_stable() -> None:
    picks = [TEST.arm_for(f"issue-{n}") for n in range(8000, 9000)]
    expect_equal(picks, [TEST.arm_for(f"issue-{n}") for n in range(8000, 9000)])
    expect(450 < picks.count("medium") < 550, f"{picks.count('medium')} of 1000 are medium")


def test_another_test_id_gives_another_split() -> None:
    other = TEST._replace(id="another")
    keys = [str(n) for n in range(50)]
    expect([TEST.arm_for(k) for k in keys] != [other.arm_for(k) for k in keys], "the id has no use")


@pytest.mark.parametrize("effort", ["high", "medium"])
def test_assign_gives_the_launch_route_and_a_line_that_reads_back(effort: str) -> None:
    got = effort_test.assign(TEST, _key(effort), None)
    expect_equal(
        got["model_selection"],
        {"instanceId": "claudeAgent", "model": TEST.model, "options": {"effort": effort}},
    )
    expect_equal(
        find_mark(f"Do it.\n\n{got['brief_line']}"), Mark(TEST.id, effort, None, _key(effort))
    )


def test_a_harder_task_keeps_its_route_and_records_the_reason() -> None:
    test = TEST._replace(harder=Route("other", "other-model", "max"))
    got = effort_test.assign(test, _key("medium"), "harder")
    expect_equal(
        got["model_selection"],
        {"instanceId": "other", "model": "other-model", "options": {"effort": "max"}},
    )
    expect_equal(find_mark(str(got["brief_line"])), Mark(TEST.id, None, "harder", _key("medium")))


def test_a_quota_route_gets_no_selection() -> None:
    got = effort_test.assign(TEST, _key("medium"), "quota")
    expect_equal((got["arm"], got["model_selection"]), (None, None))


def test_a_stopped_test_gives_the_default_pick_and_no_line() -> None:
    got = effort_test.assign(TEST._replace(active=False), _key("medium"), None)
    expect_in("'effort': 'high'", str(got["model_selection"]))
    expect_equal(got["brief_line"], None)


@pytest.mark.parametrize("key", ["issue-8500", "feat/worker-effort_test.2"])
def test_an_issue_or_a_branch_is_a_key(key: str) -> None:
    expect_equal(lane_key(key), key)


@pytest.mark.parametrize(
    "text", ["", "Fix a bug", "a$(id)", "a`id`", "a;id", 'a"b', "issue-1\n", "-x", "x" * 101]
)
def test_text_that_a_shell_could_read_is_not_a_key(text: str) -> None:
    with pytest.raises(ValueError, match="never a title"):
        lane_key(text)


# The definition


def _definition(folder: Path, change: Callable[[dict], None]) -> Path:
    raw = yaml.safe_load((effort_test.ROUTER_FOLDER / "worker-effort-test.yaml").read_text("utf-8"))
    change(raw)
    (folder / "worker-effort-test.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    router = (effort_test.ROUTER_FOLDER / "router.yaml").read_text("utf-8")
    (folder / "router.yaml").write_text(router, encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda raw: raw["arms"].update(control="low"), "is not the worker route"),
        (lambda raw: raw["arms"].update(treatment="high"), "two different arms"),
        (lambda raw: raw.update(status="paused"), "a status of active or stopped"),
    ],
)
def test_a_definition_that_cannot_be_used_is_refused(
    tmp_path: Path, change: Callable[[dict], None], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        read_test(_definition(tmp_path, change))


def test_a_stopped_test_still_reads_after_the_worker_route_changed(tmp_path: Path) -> None:
    folder = _definition(tmp_path, lambda raw: raw.update(status="stopped"))
    router = yaml.safe_load((folder / "router.yaml").read_text("utf-8"))
    router["routes"]["worker"]["effort"] = "medium"
    (folder / "router.yaml").write_text(yaml.safe_dump(router), encoding="utf-8")
    test = read_test(folder)
    expect_in("'effort': 'medium'", str(effort_test.assign(test, "issue-1", None)))
    expect_equal(test.arms, TEST.arms)
    empty = count_arm("high", [], test.model, {})
    expect_in("STOPPED", verdict(empty, empty, test))


def test_every_program_and_the_definition_are_in_the_config_version() -> None:
    root = FACTORY.parents[1]
    files = [
        *root.glob("scripts/factory/effort_test*.py"),
        *FACTORY.glob("router/*ffort-test.yaml"),
    ]
    wanted = {path.relative_to(root).as_posix() for path in files}
    expect_equal(len(wanted), 5)
    expect_equal(wanted - set(CONFIG_PATHS), set())


# The record in T3


def _link(number: int, source: str, at: str, **ended: str) -> dict[str, object]:
    return {
        "number": number, "source": source, "linkedAt": at, "host": "github.com",
        "repository": "rjmurillo/ai-agents", "snapshot": ended,
    }  # fmt: skip


def _database(path: Path, threads: list[dict]) -> Path:
    with closing(sqlite3.connect(path)) as made, made:
        made.executescript(
            "CREATE TABLE orchestration_v2_projection_threads"
            " (thread_id, project_id, created_at, payload_json);"
            "CREATE TABLE orchestration_v2_projection_messages"
            " (message_id, thread_id, role, created_at, payload_json);"
            "CREATE TABLE orchestration_v2_projection_runs"
            " (run_id, thread_id, ordinal, payload_json);"
            "CREATE TABLE orchestration_v2_projection_run_attempts (run_id, payload_json);"
        )
        for n, thread in enumerate(threads):
            name = f"t{n}"
            about = {
                "createdBy": thread.get("by", "agent"), "creationSource": "mcp",
                "pullRequests": thread.get("links", []),
            }  # fmt: skip
            made.execute(
                "INSERT INTO orchestration_v2_projection_threads VALUES (?, ?, ?, ?)",
                (
                    name,
                    thread.get("project", "p"),
                    f"2027-01-02T00:0{n}:00.000Z",
                    json.dumps(about),
                ),
            )
            for m, text in enumerate(thread.get("messages", ["Do it."])):
                made.execute(
                    "INSERT INTO orchestration_v2_projection_messages VALUES (?, ?, 'user', ?, ?)",
                    (f"{name}-{m}", name, f"2027-01-02T00:0{n}:0{m}Z", json.dumps({"text": text})),
                )
            for r, effort in enumerate(thread.get("efforts", [])):
                options = [{"id": "effort", "value": effort}]
                chosen = {"modelSelection": {"model": TEST.model, "options": options}}
                made.execute(
                    "INSERT INTO orchestration_v2_projection_runs VALUES (?, ?, ?, ?)",
                    (f"{name}-r{r}", name, r, json.dumps(chosen)),
                )
                made.execute(
                    "INSERT INTO orchestration_v2_projection_run_attempts VALUES (?, ?)",
                    (f"{name}-r{r}", json.dumps({"nativeThreadId": f"session-{n}"})),
                )
    return path


def test_lanes_come_from_the_first_message_and_the_runs(tmp_path: Path) -> None:
    line = effort_test.assign(TEST, _key("medium"), None)["brief_line"]
    late = effort_test.assign(TEST, _key("high"), None)["brief_line"]
    path = _database(
        tmp_path / "db",
        [
            {"messages": [f"Fix it.\n{line}", str(late)], "efforts": ["medium", "high"]},
            {"messages": ["No line"], "efforts": ["high"]},
            {"messages": [str(line)], "by": "user"},
            {"messages": [str(line)], "project": "other"},
        ],
    )
    first, second = read_lanes(path, "p")
    expect_equal(first.mark, Mark(TEST.id, "medium", None, _key("medium")))
    expect_equal((first.routes, first.sessions), ((MEDIUM, HIGH), ("session-0",)))
    expect_equal((second.mark, second.routes), (None, (HIGH,)))


def test_a_shared_pr_counts_once_for_the_lane_that_made_it(tmp_path: Path) -> None:
    done = {"mergedAt": "2027-01-03T00:00:00Z", "closedAt": "2027-01-03T00:00:00Z"}
    early, late = "2027-01-02T01:00:00Z", "2027-01-02T02:00:00Z"
    path = _database(
        tmp_path / "db",
        [
            {"links": [_link(1, "agent", early, **done), _link(2, "agent", early, **done)]},
            {"links": [_link(1, "created", late, **done), _link(2, "agent", late, **done)]},
        ],
    )
    expect_equal([lane.states for lane in read_lanes(path, "p")], [("merged",), ("merged",)])


def test_a_merge_after_a_takeover_is_a_rescue(tmp_path: Path) -> None:
    done = {"mergedAt": "2027-01-03T00:00:00Z"}
    at, late = "2027-01-02T01:00:00Z", "2027-01-02T02:00:00Z"
    line, harder = (
        str(effort_test.assign(TEST, _key("medium"), why)["brief_line"]) for why in (None, "harder")
    )
    made = [_link(1, "created", at, **done), _link(2, "created", at, **done)]
    later = [_link(1, "agent", late, **done), _link(3, "created", late, **done)]
    path = _database(
        tmp_path / "db",
        [
            {"messages": [line], "links": made},
            {"messages": [harder], "links": later},
            {"messages": ["Review PR 2."], "links": [_link(2, "agent", late, **done)]},
        ],
    )
    lanes = read_lanes(path, "p")
    expect_equal([lane.states for lane in lanes], [("rescued", "merged"), ("merged",), ()])
    got = count_arm("medium", lanes[:1], TEST.model, {})
    expect_equal((got.merged, got.rescued, got.decided), (1, 1, 2))


def test_only_the_work_of_the_lane_counts(tmp_path: Path) -> None:
    at = "2027-01-02T01:00:00Z"
    links = [
        _link(1, "created", at, mergedAt="2027-01-01T00:00:00Z"),
        _link(2, "user", at),
        {**_link(3, "created", at), "repository": "someone/else"},
        _link(4, "created", at),
        _link(5, "created", at, closedAt="2027-01-03T00:00:00Z"),
    ]
    (lane,) = read_lanes(_database(tmp_path / "db", [{"links": links}]), "p")
    expect_equal(lane.states, ("open", "closed"))


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "We run a Worker effort test: id=x arm=high key=k",
        "Worker effort test: id=x arm=high key=",
    ],
)
def test_text_that_is_not_the_line_gives_no_mark(text: str | None) -> None:
    expect_equal(find_mark(text), None)


# The report


def test_lanes_go_to_an_arm_or_to_a_reason() -> None:
    plain = Lane("2027-01-01", None, (), (), (), frozenset())
    other = plain._replace(mark=Mark("old-test", "high", None, "k"))
    wrong = plain._replace(mark=Mark(TEST.id, "high", None, _key("medium")))
    harder = plain._replace(mark=Mark(TEST.id, None, "harder", "k"))
    good = _lane("medium")
    found = sort_lanes([plain, other, good, plain, other, wrong, harder], TEST, TEST.arm_for)
    expect_equal(found.arms, {"high": [], "medium": [good]})
    expect_equal((found.excluded, found.invalid, found.unmarked), ({"harder": 1}, 1, 2))


def test_a_lane_keeps_its_arm_when_its_route_changes() -> None:
    lanes = [
        _lane("medium", "merged", "open", routes=(MEDIUM, HIGH), pr=1),
        _lane("medium", "closed", routes=(HIGH,), pr=2),
        _lane("medium", "open"),
    ]
    got = count_arm("medium", lanes, TEST.model, {})
    expect_equal((got.lanes, got.off_route, got.changed, got.runs), (3, 1, 1, 3))
    expect_equal((got.delivered, got.merged, got.closed, got.open), (2, 1, 1, 2))


def test_lanes_that_share_prs_are_one_delivery() -> None:
    lanes = [
        _lane("medium", "merged", pr=1),
        _lane("medium", "merged", pr=2),
        _lane("medium", "closed", first=1, second=2),
        _lane("medium", "open", pr=3),
        _lane("medium", "merged", pr=4),
    ]
    expect_equal(count_arm("medium", lanes, TEST.model, {}).delivered, 2)


@pytest.mark.parametrize(
    ("merged", "closed", "first"),
    [(7, 3, "STOP"), (8, 2, "COLLECTING"), (0, 9, "COLLECTING"), (0, 10, "STOP")],
)
def test_the_stop_rule(merged: int, closed: int, first: str) -> None:
    lanes = [_lane("medium", *["merged"] * merged, *["closed"] * closed)]
    expect_equal(_verdict([], lanes).split(":")[0], first)


def test_a_poor_control_does_not_stop_the_test() -> None:
    expect_in("COLLECTING", _verdict([_lane("high", *["closed"] * 10)], []))


@pytest.mark.parametrize(
    ("lanes", "each", "first"),
    [(10, 3, "READY"), (9, 4, "COLLECTING"), (14, 2, "COLLECTING"), (15, 2, "READY")],
)
def test_both_floors_hold_for_both_arms(lanes: int, each: int, first: str) -> None:
    large = [_lane("high", *["merged"] * 3, pr=n) for n in range(10)]
    found = [_lane("medium", *["merged"] * each, pr=n) for n in range(lanes)]
    expect_equal(_verdict(large, found).split(":")[0], first)
    expect_in("COLLECTING", _verdict([], found))


def _answer(*rows: list[object]) -> str:
    inner = json.dumps({"columns": COLUMNS, "rows": list(rows)})
    return json.dumps({"result": inner})


def test_spend_has_a_low_and_a_high_price() -> None:
    million = 1_000_000
    usage = read_usage(
        _answer(
            ["s", TEST.model, 9, million, million, million, million],
            ["s", "claude-haiku-5-5", 1, million, 0, 0, 0],
            ["fallback", "gpt-6.2-sol", 1, million, million, million, million],
        ),
        TEST,
    )
    low, high = usage["s"]
    expect_equal((round(low, 6), round(high, 6)), (29.3, 32.3))
    low, high = usage["fallback"]
    expect_equal((round(low, 6), round(high, 6)), (14.6, 14.6))


def test_the_report_shows_spend_per_merged_pr_and_no_private_id() -> None:
    lanes = [_lane("medium", "merged", "merged", sessions=("private-1", "private-2"))]
    found = sort_lanes(lanes, TEST, TEST.arm_for)
    text = render(found, TEST, {"private-1": (10.0, 20.0)})
    expect_in("| 2 of 2 | 0 | 0 | 10.00 to 20.00 | 1 | 5.00 to 10.00 |", text)
    expect_in("| high | 0 | 0 | 0 | 0 | 0 | 0 of 0 | 0 | 0 | unknown | 0 | unknown |", text)
    expect_not_in("private", text)
    expect_not_in(_key("medium"), text)


def test_an_unknown_model_or_a_cut_answer_is_refused() -> None:
    with pytest.raises(ValueError, match="no list price for new-model"):
        read_usage(_answer(["s", "new-model", 1, 1, 1, 1, 1]), TEST)
    row = ["s", TEST.model, 1, 1, 1, 1, 1]
    with pytest.raises(ValueError, match="the query limit cut it"):
        read_usage(_answer(*[row] * 5000), TEST)


def test_the_query_names_each_session_once() -> None:
    lanes = [_lane("medium", sessions=("b", "a")), _lane("high", sessions=("b",)), _lane("high")]
    call = usage_call(sort_lanes(lanes, TEST, TEST.arm_for)) or {}
    wanted = {"sessions": ["a", "b"], "since": "2027-01-02 00:00:00.000"}
    expect(call["params"] == wanted, f"the query has other parameters: {call['params']}")
    expect_equal(usage_call(sort_lanes([_lane("high")], TEST, TEST.arm_for)), None)


# The command line


def test_the_commands_run_on_a_database(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    line = str(effort_test.assign(TEST, _key("medium"), None)["brief_line"])
    source = [
        "--database",
        str(_database(tmp_path / "db", [{"messages": [line], "efforts": ["medium"]}])),
    ]
    source += ["--project", "p"]
    expect_equal(effort_test.main(["query", *source]), 0)
    expect_equal(json.loads(capsys.readouterr().out)["params"]["sessions"], ["session-0"])
    usage = tmp_path / "usage.json"
    usage.write_text(_answer(["session-0", TEST.model, 1, 0, 1_000_000, 0, 0]), encoding="utf-8")
    expect_equal(effort_test.main(["report", *source, "--usage", str(usage)]), 0)
    expect_in("20.00 to 20.00", capsys.readouterr().out)


def test_assign_stops_the_treatment_by_itself(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    line = str(effort_test.assign(TEST, _key("medium"), None)["brief_line"])
    at, end = "2027-01-02T01:00:00Z", "2027-01-03T00:00:00Z"
    for closed, wanted in ((9, "medium"), (10, None)):
        links = [_link(n, "created", at, closedAt=end) for n in range(closed)]
        path = str(_database(tmp_path / str(closed), [{"messages": [line], "links": links}]))
        call = ["assign", "--database", path, "--project", "p", "--key", _key("medium")]
        expect_equal(effort_test.main(call), 0)
        got = json.loads(capsys.readouterr().out)
        expect_equal(got["arm"], wanted)
    expect_equal(got["model_selection"]["options"], {"effort": "high"})
    expect_equal(find_mark(got["brief_line"]), Mark(TEST.id, None, "stopped", _key("medium")))


@pytest.mark.parametrize(
    "arguments",
    [
        ["assign", "--project", "p", "--key", "Fix it"],
        ["assign", "--database", "no-such-file", "--project", "p", "--key", "issue-1"],
        ["report", "--database", "no-such-file", "--project", "p"],
    ],
)
def test_a_bad_input_exits_with_two(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    expect_equal(effort_test.main(arguments), 2)
    expect_in("effort_test: ", capsys.readouterr().err)


def test_a_query_without_lanes_exits_with_two(tmp_path: Path) -> None:
    path = str(_database(tmp_path / "db", []))
    expect_equal(effort_test.main(["query", "--database", path, "--project", "p"]), 2)


# The pages


@pytest.mark.parametrize("page", ["dispatcher/dispatcher.md", "router/WORKER-EFFORT-TEST.md"])
def test_each_command_on_a_page_parses(page: str) -> None:
    text = (FACTORY / page).read_text(encoding="utf-8").replace("\\\n", " ")
    calls = [
        line.split("effort_test ")[1]
        for line in text.splitlines()
        if "factory.effort_test " in line
    ]
    expect(bool(calls), f"{page} names no command")
    for call in calls:
        effort_test._parser().parse_args([part.strip("<>") for part in call.split()])


def test_the_launch_rule_and_the_ruling_name_the_test() -> None:
    page = (FACTORY / "dispatcher/dispatcher.md").read_text(encoding="utf-8")
    rule = " ".join(page.split("### Worker effort test\n")[1].split("\n### ")[0].split())
    for phrase in ("`model_selection`", "`brief_line`", "--exclude harder", "--exclude quota"):
        expect_in(phrase, rule)
    ruling = (FACTORY / "threads.md").read_text(encoding="utf-8")
    expect_in("dispatcher/dispatcher.md#worker-effort-test", ruling)


def test_the_page_states_the_numbers_of_the_definition() -> None:
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    expect_in(f"`{TEST.arms[0]}` (control, the current route) and `{TEST.arms[1]}`", page)
    expect_in(f"has {TEST.stop_after} or more decided PRs", page)
    expect_in(f"merged under {TEST.min_success_rate:.0%}", page)
