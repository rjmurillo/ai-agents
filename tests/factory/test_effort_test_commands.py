"""Tests for the worker effort test: the command line, and the pages that name it."""

from __future__ import annotations

import json
from math import comb
from typing import TYPE_CHECKING

import pytest

from scripts.factory import effort_test
from scripts.factory.effort_test_lanes import Mark, find_mark
from scripts.factory.model_frontier_pairs import MIN_DECIDED
from tests.factory.effort_test_helpers import (
    FACTORY,
    LIVE,
    TEST,
    answer,
    database,
    definition_in,
    key_of,
    link,
)
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path


# The command line


def test_the_commands_run_on_a_database(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    line = str(effort_test.assign(TEST, key_of("medium"))["brief_line"])
    source = [
        "--database",
        str(database(tmp_path / "db", [{"messages": [line], "efforts": ["medium"]}])),
    ]
    source += ["--project", "p"]
    expect_equal(effort_test.main(["query", *source]), 0)
    expect_equal(json.loads(capsys.readouterr().out)["params"]["sessions"], ["session-0"])
    usage = tmp_path / "usage.json"
    usage.write_text(answer(["session-0", TEST.model, 1, 0, 1_000_000, 0, 0]), encoding="utf-8")
    expect_equal(effort_test.main(["report", *source, "--usage", str(usage)]), 0)
    report = capsys.readouterr().out
    expect_in("20.00 to 20.00", report)
    expect_in(f"Test {TEST.id}, read at 20", report)


def test_assign_stops_the_treatment_by_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(effort_test, "ROUTER_FOLDER", definition_in(tmp_path))
    line = str(effort_test.assign(TEST, key_of("medium"))["brief_line"])
    at, end = "2027-01-02T01:00:00Z", "2027-01-03T00:00:00Z"
    for closed, wanted in ((9, "medium"), (10, None)):
        links = [link(n, "created", at, closedAt=end) for n in range(closed)]
        path = str(database(tmp_path / str(closed), [{"messages": [line], "links": links}]))
        call = ["assign", "--database", path, "--project", "p", "--key", key_of("medium")]
        expect_equal(effort_test.main(call), 0)
        got = json.loads(capsys.readouterr().out)
        expect_equal(got["arm"], wanted)
        expect_not_in("switch rule", got["state"])
    expect_equal(got["model_selection"]["options"], {"effort": "high"})
    expect_equal(find_mark(got["brief_line"]), Mark(TEST.id, None, "stopped", key_of("medium")))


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


@pytest.mark.parametrize("call", [["assign", "--key", "issue-1"], ["report"], ["query"]])
def test_an_unknown_project_exits_with_two(
    tmp_path: Path, call: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    path = str(database(tmp_path / "db", [{}]))
    expect_equal(effort_test.main([*call, "--database", path, "--project", "typo"]), 2)
    expect_in("no thread of the project 'typo'", capsys.readouterr().err)


@pytest.mark.parametrize("text", ["", "[]", '{"rows": []}', '{"columns": ["model"], "rows": [[]]}'])
def test_a_bad_usage_file_exits_with_two(
    tmp_path: Path, text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    usage = tmp_path / "usage.json"
    usage.write_text(text, encoding="utf-8")
    path = str(database(tmp_path / "db", [{}]))
    call = ["report", "--database", path, "--project", "p", "--usage", str(usage)]
    expect_equal(effort_test.main(call), 2)
    expect_in("effort_test: ", capsys.readouterr().err)


def test_a_damaged_pr_link_exits_with_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    damaged = {**link(1, "created", "2027-01-02T01:00:00Z"), "snapshot": "text"}
    path = str(database(tmp_path / "db", [{"links": [damaged]}]))
    expect_equal(effort_test.main(["report", "--database", path, "--project", "p"]), 2)
    expect_in("effort_test: AttributeError", capsys.readouterr().err)


def test_a_wrong_database_path_makes_no_file(tmp_path: Path) -> None:
    path = tmp_path / "typo.sqlite"
    expect_equal(effort_test.main(["report", "--database", str(path), "--project", "p"]), 2)
    expect(not path.exists(), "the command made a database")


def test_a_query_without_lanes_exits_with_two(tmp_path: Path) -> None:
    path = str(database(tmp_path / "db", [{}]))
    expect_equal(effort_test.main(["query", "--database", path, "--project", "p"]), 2)


# The pages


def test_each_command_on_the_page_parses() -> None:
    page = FACTORY / "router/WORKER-EFFORT-TEST.md"
    text = page.read_text(encoding="utf-8").replace("\\\n", " ")
    calls = [
        line.split("effort_test ")[1]
        for line in text.splitlines()
        if "factory.effort_test " in line
    ]
    expect_equal({call.split()[0] for call in calls}, {"assign", "query", "report"})
    for call in calls:
        effort_test.build_parser().parse_args([part.strip("<>") for part in call.split()])


def test_the_launch_rule_and_the_ruling_name_the_test() -> None:
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    rule = " ".join(page.split("## Launch a worker\n")[1].split("\n## ")[0].split())
    for phrase in (
        "`model_selection`",
        "`brief_line`",
        "`Worker effort test: none`",
        "--exclude harder",
        "--exclude quota",
        "starts with `STOP:` or `READY:`, put that line in your report",
    ):
        expect_in(phrase, rule)
    for reader in ("threads.md", "director.md", "dispatcher/dispatcher.md"):
        text = (FACTORY / reader).read_text(encoding="utf-8")
        expect_in("router/WORKER-EFFORT-TEST.md#launch-a-worker", text)


def test_the_page_states_the_numbers_of_the_definition() -> None:
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    expect_in(f"`{TEST.arms[0]}` (control, the current route) and `{TEST.arms[1]}`", page)
    expect_in(f"has {LIVE.stop_after} or more decided PRs", page)
    expect_in(f"merged under {TEST.min_success_rate:.0%}", page)


@pytest.mark.parametrize(("rate", "text"), [(0.9, "{} at a true merge"), (0.85, "{} at 85%")])
def test_the_page_states_the_chance_of_a_second_stop(rate: float, text: str) -> None:
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    rest = MIN_DECIDED - 10
    chance = sum(
        comb(rest, k) * rate**k * (1 - rate) ** (rest - k)
        for k in range(rest + 1)
        if 7 + k < TEST.min_success_rate * MIN_DECIDED
    )
    after = " ".join(page.split("### After a STOP\n")[1].split())
    expect_in(f"`stop_after_decided_prs: {MIN_DECIDED}`", after)
    expect_in("After 7 merged of 10", after)
    expect_in(text.format(f"{chance:.0%}"), after)
