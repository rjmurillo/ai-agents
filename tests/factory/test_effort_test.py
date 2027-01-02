"""Tests for the worker effort test: the assignment and its definition."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.factory import effort_test
from scripts.factory.dispatcher_state import CONFIG_PATHS
from scripts.factory.effort_test_arms import arm as count_arm
from scripts.factory.effort_test_config import Route, lane_key, read_test
from scripts.factory.effort_test_lanes import Mark, find_mark
from scripts.factory.effort_test_report import verdict
from tests.factory.effort_test_helpers import FACTORY, TEST, database, definition_in, key_of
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


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda raw: raw["arms"].update(control="low"), "is not the worker route"),
        (lambda raw: raw["arms"].update(treatment="high"), "two different arms"),
        (lambda raw: raw.update(status="paused"), "a status of active or stopped"),
        (lambda raw: raw.pop("started_at"), "needs a started_at"),
        (lambda raw: raw.update(started_at="2027-01-01T20:44:11Z"), "needs a started_at"),
        (
            lambda raw: raw.update(started_at=yaml.safe_load("2027-01-01 20:44:11")),
            "a time and a zone",
        ),
    ],
)
def test_a_definition_that_cannot_be_used_is_refused(
    tmp_path: Path, change: Callable[[dict], None], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        read_test(definition_in(tmp_path, change))


def test_the_start_is_in_the_time_format_of_t3(tmp_path: Path) -> None:
    start = datetime(2027, 1, 1, 14, 44, 11, tzinfo=timezone(timedelta(hours=-6)))
    test = read_test(definition_in(tmp_path, lambda raw: raw.update(started_at=start)))
    expect_equal(test.started_at, "2027-01-01T20:44:11.000Z")


@pytest.mark.parametrize("text", ["id: x\n", "id: [\n", ""])
def test_a_broken_definition_exits_with_two(
    tmp_path: Path, text: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = definition_in(tmp_path)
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
    folder = definition_in(tmp_path, lambda raw: raw.update(status="stopped"))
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
        *root.glob("scripts/factory/model_frontier_switch.py"),
        *root.glob("scripts/factory/router_capture.py"),
    ]
    wanted = {path.relative_to(root).as_posix() for path in files}
    expect_equal(len(wanted), 9)
    expect_equal(wanted - set(CONFIG_PATHS), set())
