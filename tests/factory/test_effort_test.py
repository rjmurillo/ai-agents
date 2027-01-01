"""Tests for the worker effort test: the assignment, its definition, and the command line."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.factory import effort_test
from scripts.factory.dispatcher_state import CONFIG_PATHS
from scripts.factory.effort_test_config import Route, lane_key, read_test
from scripts.factory.effort_test_lanes import Mark, find_mark
from scripts.factory.effort_test_report import arm as count_arm
from scripts.factory.effort_test_report import verdict
from tests.factory.effort_test_helpers import FACTORY, TEST, answer, database, key_of, link
from tests.lib.expectations import expect, expect_equal, expect_in

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_core import Json, JsonObject


# The assignment


def test_the_assignment_needs_only_the_key_and_is_stable() -> None:
    picks = [TEST.arm_for(f"issue-{n}") for n in range(8000, 9000)]
    expect_equal(picks, [TEST.arm_for(f"issue-{n}") for n in range(8000, 9000)])
    expect(picks.count("medium") in range(451, 550), f"{picks.count('medium')} of 1000 are medium")


@pytest.mark.parametrize(("issue", "effort"), [(8691, "high"), (8692, "medium"), (8698, "high")])
def test_the_arm_follows_the_first_byte_of_the_hash(issue: int, effort: str) -> None:
    # Worked out by hand: printf 'worker-effort-2027-01\nissue-8692' | sha256sum
    test = TEST._replace(id="worker-effort-2027-01", arms=("high", "medium"))
    expect_equal(test.arm_for(f"issue-{issue}"), effort)


def test_another_test_id_gives_another_split() -> None:
    other = TEST._replace(id="another")
    keys = [str(n) for n in range(50)]
    expect([TEST.arm_for(k) for k in keys] != [other.arm_for(k) for k in keys], "the id has no use")


@pytest.mark.parametrize("effort", ["high", "medium"])
def test_assign_gives_the_launch_route_and_a_line_that_reads_back(effort: str) -> None:
    got = effort_test.assign(TEST, key_of(effort))
    options: JsonObject = {"effort": effort}
    wanted: Json = {"instanceId": "claudeAgent", "model": TEST.model, "options": options}
    expect_equal(got["model_selection"], wanted)
    expect_equal(
        find_mark(f"Do it.\n\n{got['brief_line']}"), Mark(TEST.id, effort, None, key_of(effort))
    )


def test_a_harder_task_keeps_its_route_and_records_the_reason() -> None:
    test = TEST._replace(harder=Route("other", "other-model", "max"))
    got = effort_test.assign(test, key_of("medium"), {"harder"})
    options: JsonObject = {"effort": "max"}
    wanted: Json = {"instanceId": "other", "model": "other-model", "options": options}
    expect_equal(got["model_selection"], wanted)
    expect_equal(find_mark(str(got["brief_line"])), Mark(TEST.id, None, "harder", key_of("medium")))


def test_a_quota_route_gets_no_selection() -> None:
    got = effort_test.assign(TEST, key_of("medium"), {"quota"})
    expect_equal((got["arm"], got["model_selection"]), (None, None))


def test_a_harder_task_on_a_quota_route_records_both_reasons(tmp_path: Path) -> None:
    call = ["assign", "--project", "p", "--key", "issue-1", "--exclude", "quota"]
    args = effort_test.build_parser().parse_args([*call, "--exclude", "harder"])
    args.database = database(tmp_path / "db", [{}])
    got = json.loads(args.run(args, TEST))
    expect_equal((got["model_selection"], got["excluded"]), (None, "harder,quota"))
    expect_equal(find_mark(got["brief_line"]), Mark(TEST.id, None, "harder,quota", "issue-1"))
    expect_in("COLLECTING", got["state"])


def test_a_codex_route_names_its_own_option() -> None:
    test = TEST._replace(default=Route("codex", "gpt-6.2-sol", "high"), active=False)
    got = str(effort_test.assign(test, "issue-1")["model_selection"])
    expect_in("'options': {'reasoningEffort': 'high'}", got)


@pytest.mark.parametrize(("given", "listed"), [((), "stopped"), (("harder",), "harder")])
def test_a_stopped_test_gives_the_class_pick_and_still_a_line(
    given: tuple[str, ...], listed: str
) -> None:
    key = key_of("medium")
    got = effort_test.assign(TEST._replace(active=False), key, given)
    expect_in("'effort': 'high'", str(got["model_selection"]))
    expect_equal(find_mark(str(got["brief_line"])), Mark(TEST.id, None, listed, key))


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


def _definition(folder: Path, change: Callable[[dict], None] | None = None) -> Path:
    raw = yaml.safe_load((effort_test.ROUTER_FOLDER / "worker-effort-test.yaml").read_text("utf-8"))
    raw["status"] = "active"
    if change:
        change(raw)
    (folder / "worker-effort-test.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    router = yaml.safe_load((effort_test.ROUTER_FOLDER / "router.yaml").read_text("utf-8"))
    router["routes"]["worker"]["effort"] = TEST.arms[0]
    (folder / "router.yaml").write_text(yaml.safe_dump(router), encoding="utf-8")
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


@pytest.mark.parametrize("text", ["id: x\n", "id: [\n", ""])
def test_a_broken_definition_exits_with_two(
    tmp_path: Path, text: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = _definition(tmp_path)
    (folder / "worker-effort-test.yaml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(effort_test, "ROUTER_FOLDER", folder)
    expect_equal(effort_test.main(["assign", "--project", "p", "--key", "issue-1"]), 2)
    expect_in("effort_test: ", capsys.readouterr().err)


def test_the_list_prices_are_the_ones_of_the_frontier_page() -> None:
    page = (FACTORY / "router/FRONTIER.md").read_text(encoding="utf-8")
    table = page.split("### List prices\n")[1].split(" --- |\n")[1].split("\n\n")[0]
    prices = {}
    for row in table.splitlines():
        names, *numbers = [cell.strip() for cell in row.strip("|").split("|")]
        for name in names.lower().split(", "):
            claude = f"claude-{name.replace(' ', '-').replace('.', '-')}"
            model = name if name.startswith("gpt") else claude
            prices[model] = dict(
                zip(("input", "output", "cache_read"), map(float, numbers), strict=True)
            )
    for model, rates in TEST.list_prices.items():
        expect_equal((model, rates), (model, prices.get(model)))


def test_a_stopped_test_still_reads_after_the_worker_route_changed(tmp_path: Path) -> None:
    folder = _definition(tmp_path, lambda raw: raw.update(status="stopped"))
    router = yaml.safe_load((folder / "router.yaml").read_text("utf-8"))
    router["routes"]["worker"]["effort"] = "medium"
    (folder / "router.yaml").write_text(yaml.safe_dump(router), encoding="utf-8")
    test = read_test(folder)
    expect_in("'effort': 'medium'", str(effort_test.assign(test, "issue-1")))
    expect_equal(test.arms, TEST.arms)
    empty = count_arm("high", [], test.model, {})
    expect_in("STOPPED", verdict(empty, empty, test))


def test_every_program_and_the_definition_are_in_the_config_version() -> None:
    root = FACTORY.parents[1]
    files = [
        *root.glob("scripts/factory/effort_test*.py"),
        *FACTORY.glob("router/*ffort-test.yaml"),
        *root.glob("scripts/factory/model_frontier_pairs.py"),
        *root.glob("scripts/factory/router_capture.py"),
    ]
    wanted = {path.relative_to(root).as_posix() for path in files}
    expect_equal(len(wanted), 7)
    expect_equal(wanted - set(CONFIG_PATHS), set())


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
    monkeypatch.setattr(effort_test, "ROUTER_FOLDER", _definition(tmp_path))
    line = str(effort_test.assign(TEST, key_of("medium"))["brief_line"])
    at, end = "2027-01-02T01:00:00Z", "2027-01-03T00:00:00Z"
    for closed, wanted in ((9, "medium"), (10, None)):
        links = [link(n, "created", at, closedAt=end) for n in range(closed)]
        path = str(database(tmp_path / str(closed), [{"messages": [line], "links": links}]))
        call = ["assign", "--database", path, "--project", "p", "--key", key_of("medium")]
        expect_equal(effort_test.main(call), 0)
        got = json.loads(capsys.readouterr().out)
        expect_equal(got["arm"], wanted)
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
    names = ("`model_selection`", "`brief_line`", "--exclude harder", "--exclude quota")
    fallback = "`Worker effort test: none`"
    for phrase in (
        *names,
        fallback,
        "starts with `STOP:` or `READY:`, put that line in your report",
    ):
        expect_in(phrase, rule)
    for reader in ("threads.md", "dispatcher/dispatcher.md"):
        text = (FACTORY / reader).read_text(encoding="utf-8")
        expect_in("router/WORKER-EFFORT-TEST.md#launch-a-worker", text)


def test_the_page_states_the_numbers_of_the_definition() -> None:
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    expect_in(f"`{TEST.arms[0]}` (control, the current route) and `{TEST.arms[1]}`", page)
    expect_in(f"has {TEST.stop_after} or more decided PRs", page)
    expect_in(f"merged under {TEST.min_success_rate:.0%}", page)
