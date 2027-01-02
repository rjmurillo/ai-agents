"""Tests for the launches that skip the worker effort test, and for the handoff of a launch."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING

import pytest

from scripts.factory import effort_test
from scripts.factory.effort_test_lanes import HANDOFF, find_mark, private_list, read_lanes
from scripts.factory.effort_test_report import render, sort_lanes
from tests.factory.effort_test_helpers import FACTORY, TEST, database, key_of
from tests.lib.expectations import expect, expect_equal, expect_in, expect_not_in

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.factory.effort_test_report import Sorted

LINE = str(effort_test.assign(TEST, key_of("medium"))["brief_line"])
SLOT = "<brief of the worker>"


def handoff_brief(problem: str) -> str:
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    template = page.split("### Hand off a launch\n")[1].split("```text\n")[1].split("```")[0]
    expect_equal(template.count(SLOT), 1)
    return template.replace(SLOT, problem)


def sorted_from(path: Path, *threads: dict) -> Sorted:
    return sort_lanes(read_lanes(database(path, list(threads)), "p"), TEST)


@pytest.mark.parametrize(
    "problem", ["Fix it.", f"Fix it.\n{LINE}", "Fix it.\nWorker effort test: none"]
)
def test_the_handoff_brief_of_the_page_has_its_own_count(tmp_path: Path, problem: str) -> None:
    brief = handoff_brief(problem)
    expect_equal(find_mark(brief), None)
    found = sorted_from(tmp_path / "db", {"messages": [brief]})
    expect_equal((found.handoffs, found.unmarked, found.misplaced, found.failed), (1, 0, 0, 0))
    expect_equal(found.arms, {"high": [], "medium": []})
    expect_in("; 1 that only launch a worker.", render(found, TEST, {}))


def test_the_worker_of_a_handoff_joins_its_arm(tmp_path: Path) -> None:
    worker = {"messages": [f"Fix it.\n{LINE}"], "efforts": ["medium"]}
    found = sorted_from(tmp_path / "db", {"messages": [handoff_brief("Fix it.")]}, worker)
    expect_equal((len(found.arms["medium"]), found.handoffs, found.unmarked), (1, 1, 0))


def test_a_handoff_line_inside_a_brief_hides_no_skipped_launch(tmp_path: Path) -> None:
    found = sorted_from(tmp_path / "db", {"messages": [f"Quote:\n{HANDOFF}\nFix it."]})
    expect_equal((found.handoffs, found.unmarked), (0, 1))


def test_a_worker_of_an_agent_tool_is_in_no_count(tmp_path: Path) -> None:
    child = {"messages": [f"Fix it.\n{LINE}"], "source": "provider"}
    found = sorted_from(tmp_path / "db", child, child | {"messages": ["Fix it."]})
    expect_equal((found.arms["medium"], found.unmarked), ([], 0))
    page = (FACTORY / "router/WORKER-EFFORT-TEST.md").read_text(encoding="utf-8")
    expect_in("Launch with `t3_thread_launch`", page)


def test_the_skipped_threads_are_listed_with_their_launcher(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = database(tmp_path / "db", [{}, {"messages": [LINE]}, {"messages": [HANDOFF]}, {}])
    about = {"title": "A\n\x1b[2Jtitle", "linkOrigin": {"label": "watch"}}
    with closing(sqlite3.connect(path)) as made, made:
        made.execute(
            "UPDATE orchestration_v2_projection_threads"
            " SET payload_json = json_patch(payload_json, ?) WHERE thread_id = 't3'",
            (json.dumps(about),),
        )
    source = ["--database", str(path), "--project", "p"]
    expect_equal(effort_test.main(["report", *source, "--skipped"]), 0)
    text = capsys.readouterr().out
    expect(text.isascii() and "\x1b" not in text, "a title reached the terminal unescaped")
    first, second = (json.loads(line) for line in text.splitlines())
    expect_equal((first["thread"], first["launcher"], first["title"]), ("t0", None, None))
    expect_equal((second["thread"], second["launcher"]), ("t3", "watch"))
    expect_equal(second["title"], about["title"])
    expect_equal(effort_test.main(["report", *source]), 0)
    report = capsys.readouterr().out
    expect_in("; 2 other agent threads without a test line", report)
    for private in ("t3", "title", "watch"):
        expect_not_in(private, report)


def test_the_list_is_empty_when_no_launch_skipped_the_test(tmp_path: Path) -> None:
    expect_equal(private_list(sorted_from(tmp_path / "db", {"messages": [LINE]}).skipped), "")


def test_the_list_takes_no_usage_file() -> None:
    with pytest.raises(SystemExit) as stopped:
        effort_test.main(["report", "--project", "p", "--skipped", "--usage", "x"])
    expect_equal(stopped.value.code, 2)
