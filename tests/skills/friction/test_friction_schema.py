"""The schema v1 parser: sections, fences, bullets, and number limits."""

from __future__ import annotations

import ast
import sys
import time

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.friction.skill_modules import SCRIPTS_DIR, friction_schema

MAX_SECONDS = 2


def _section(text: str) -> friction_schema.Section:
    return friction_schema.sections(f"## Evidence\n{text}")["Evidence"]


def test_a_repeated_heading_adds_its_lines_to_the_first_section() -> None:
    found = friction_schema.sections("## A\n- x: 1\n## B\nb\n## A\n- y: 2\n")
    expect_equal(found["A"].bullets, ["- x: 1", "- y: 2"])
    expect_equal(list(found), ["A", "B"])


def test_a_heading_inside_a_fence_is_text_of_the_open_section() -> None:
    found = friction_schema.sections("## A\n~~~\n## B\n~~~\nend\n")
    expect_equal(list(found), ["A"])
    expect("## B" in found["A"].lines, "the fenced text was dropped")


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"])
def test_every_line_ending_reads_the_same(ending: str) -> None:
    body = ending.join(["## A", "- x: 1", "- y: 2"])
    expect_equal(friction_schema.sections(body)["A"].bullets, ["- x: 1", "- y: 2"])


def test_a_body_with_no_heading_has_no_sections() -> None:
    expect_equal(friction_schema.sections("text\n- x: 1\n"), {})
    expect_equal(friction_schema.sections(""), {})


@pytest.mark.parametrize("indent", ["", " ", "  ", "   "])
def test_a_bullet_may_have_up_to_three_spaces(indent: str) -> None:
    expect_equal(_section(f"{indent}- x: 1  ").bullets, ["- x: 1"])


@pytest.mark.parametrize("indent", ["    ", "\t", "      "])
def test_a_deeper_indent_is_code_or_a_nested_item(indent: str) -> None:
    expect_equal(_section(f"{indent}- x: 1").bullets, [])


def test_a_nested_item_is_not_read() -> None:
    text = "- 100 tokens\n  - 60 tokens\n   - 40 tokens\n- 5 retries\n"
    expect_equal(_section(text).bullets, ["- 100 tokens", "- 5 retries"])


@pytest.mark.parametrize("parent", ["+ total", "1. total", "* total"])
def test_an_item_nested_under_another_marker_is_not_read(parent: str) -> None:
    found = _section(f"{parent}\n   - 60 tokens\n").bullets
    expect("- 60 tokens" not in found, str(found))


@pytest.mark.parametrize("between", ["\nRetries on main:\n\n", "### Counts\n", "\nCounts:\n"])
def test_an_indented_item_after_the_list_ends_is_read(between: str) -> None:
    text = f"- 100 tokens\n{between}  - 50 tokens\n"
    expect_equal(_section(text).bullets, ["- 100 tokens", "- 50 tokens"])


def test_a_repeated_section_starts_a_new_list() -> None:
    found = friction_schema.sections("## A\n- x: 1\n## A\n  - y: 2\n")
    expect_equal(found["A"].bullets, ["- x: 1", "- y: 2"])


def test_items_one_space_apart_are_siblings() -> None:
    expect_equal(_section("- x: 1\n - y: 2").bullets, ["- x: 1", "- y: 2"])


@pytest.mark.parametrize(
    "fence",
    [
        "- ```\n  ## log\n  ```",
        "  - ~~~\n    ## log\n    ~~~",
        "1. ```\n   ## log\n   ```",
        "- ```\n  ## never closed",
        "- log:\n  ```\n  never closed",
        "- log:\n   ```\n   x\n    ```",
        "- ```\n\tboom\n  ```",
        "- a\n  - b\n    ```\n    x\n    ```",
    ],
)
def test_a_fence_inside_a_list_item_ends_with_the_item(fence: str) -> None:
    found = friction_schema.sections(f"## A\n{fence}\n## B\n- y: 2\n")
    expect_equal(list(found), ["A", "B"])
    expect_equal(found["B"].bullets, ["- y: 2"])


def test_unfenced_drops_only_the_fenced_lines() -> None:
    expect_equal(friction_schema.unfenced("a\r\n```\nb\n```\nc"), "a\nc")


def test_an_unclosed_fence_hides_the_rest_of_the_body() -> None:
    found = friction_schema.sections("## A\n```\n- x: 1\n## B\n- y: 2\n")
    expect_equal(list(found), ["A"])
    expect_equal(found["A"].bullets, [])


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("7", 7.0),
        ("1,703.8", 1703.8),
        ("1" * 41, float("1" * 41)),
        ("1" * 42, None),
        ("1." + "1" * 41, None),
        ("+7", None),
        ("1_000", None),
        ("7.", None),
        ("", None),
    ],
)
def test_cost_numbers(text: str, number: float | None) -> None:
    expect_equal(friction_schema.cost_number(text), number)


@pytest.mark.parametrize(
    ("text", "plain", "whole"),
    [
        ("7", 7, 7),
        ("1,000", None, 1000),
        ("1" * 25, int("1" * 25), int("1" * 25)),
        ("1" * 26, None, None),
        ("1.5", None, None),
        ("-1", None, None),
    ],
)
def test_counts(text: str, plain: int | None, whole: int | None) -> None:
    expect_equal(friction_schema.plain_count(text), plain)
    expect_equal(friction_schema.whole_number(text), whole)


def test_a_bullet_keeps_a_tab_inside_its_text() -> None:
    section = friction_schema.sections("## A\n- Reason: a\tb\n-\tkey: 1\n")["A"]
    expect_equal(section.bullets, ["- Reason: a\tb", "- key: 1"])


def test_a_heading_line_of_many_spaces_is_read_in_linear_time() -> None:
    # The old pattern took 13 seconds on this line.
    body = "## a" + " " * 65_000 + "b\n- x: 1\n"
    started = time.perf_counter()
    found = friction_schema.sections(body)
    expect(time.perf_counter() - started < MAX_SECONDS, "the heading pattern backtracks")
    expect_equal([section.bullets for section in found.values()], [["- x: 1"]])


def test_the_rows_of_other_lines_are_none() -> None:
    expect_equal(friction_schema.cost_row("- 7"), None)
    expect_equal(friction_schema.count_row("- a link"), None)
    expect_equal(friction_schema.rate_parts("7 of 7"), None)


def test_the_module_imports_only_the_standard_library() -> None:
    # The gate ships in the plugin roots and runs under a bare python3.
    tree = ast.parse((SCRIPTS_DIR / "friction_schema.py").read_text(encoding="utf-8"))
    nodes = list(ast.walk(tree))
    names = [alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names]
    names += [node.module or "" for node in nodes if isinstance(node, ast.ImportFrom)]
    foreign = [name for name in names if name.split(".")[0] not in sys.stdlib_module_names]
    expect_equal(foreign, [])
