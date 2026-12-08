"""Tests for scripts/lean_frontmatter.py."""

from __future__ import annotations

import re
from typing import TypeVar

import pytest
import yaml

from scripts import lean_frontmatter as lean

KEY = "disable-model-invocation"
KEY_ON = True
_T = TypeVar("_T")
JsonValue = lean.JsonValue


def _expect(message: str, *, ok: bool) -> None:
    if not ok:
        pytest.fail(message)


def _expect_equal(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _frontmatter(text: str) -> dict[str, lean.JsonValue]:
    return yaml.safe_load(text.replace("\r\n", "\n").split("---\n")[1])


def test_adds_key_at_end_of_frontmatter() -> None:
    out = lean.set_user_started("---\nname: a\ndescription: d\n---\n# A\n")
    _expect_equal(out, "---\nname: a\ndescription: d\ndisable-model-invocation: true\n---\n# A\n")


def test_sets_existing_false_key_to_true() -> None:
    out = lean.set_user_started("---\nname: a\ndisable-model-invocation: false\n---\nbody\n")
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)
    _expect_equal(out.count(KEY), 1)


def test_keeps_crlf_line_endings() -> None:
    out = lean.set_user_started("---\r\nname: a\r\n---\r\nbody\r\n")
    _expect_equal(out, "---\r\nname: a\r\ndisable-model-invocation: true\r\n---\r\nbody\r\n")


def test_line_ending_comes_from_opening_line() -> None:
    out = lean.set_user_started("---\nname: a\n---\nbody\r\n")
    _expect_equal(out, "---\nname: a\ndisable-model-invocation: true\n---\nbody\r\n")


def test_keeps_indent_of_indented_mapping() -> None:
    text = "---\n  name: a\n  disable-model-invocation: false\n---\nbody\n"
    out = lean.set_user_started(text)
    _expect_equal(out, "---\n  name: a\n  disable-model-invocation: true\n---\nbody\n")
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)


def test_inserts_key_at_mapping_indent() -> None:
    out = lean.set_user_started("---\n  name: a\n---\nbody\n")
    _expect_equal(out, "---\n  name: a\n  disable-model-invocation: true\n---\nbody\n")


def test_indented_comment_does_not_set_the_indent() -> None:
    text = "---\n  # c\nname: a\ndisable-model-invocation: false\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out, "---\n  # c\nname: a\ndisable-model-invocation: true\n---\n")
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)


def test_nested_key_is_not_the_top_level_key() -> None:
    text = "---\nname: a\nmeta:\n  disable-model-invocation: false\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out.count(KEY), 2)
    _expect_equal(_frontmatter(out)[KEY], KEY_ON)


def test_body_dashes_do_not_end_frontmatter_search() -> None:
    out = lean.set_user_started("---\nname: a\n---\ntext\n---\nmore\n")
    _expect_equal(out, "---\nname: a\ndisable-model-invocation: true\n---\ntext\n---\nmore\n")


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("# no frontmatter\n", "no opening '---' line"),
        ("---\nname: a\nno close\n", "no closing '---' line"),
        ("", "no opening '---' line"),
        (
            "---\ndisable-model-invocation:\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: >\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: >-\n  x\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: |2\n  x\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: # c\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: !!bool\n  false\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\ndisable-model-invocation: fal\n  se\n---\n",
            "would change or break other frontmatter values",
        ),
        (
            "---\r\ndisable-model-invocation:\r\n  false\r\n---\r\n",
            "would change or break other frontmatter values",
        ),
    ],
)
def test_rejects_missing_frontmatter(text: str, reason: str) -> None:
    with pytest.raises(lean.FrontmatterError, match=re.escape(reason)):
        lean.set_user_started(text)


def test_null_key_before_a_sibling_is_set_to_true() -> None:
    out = lean.set_user_started("---\ndisable-model-invocation:\nname: a\n---\n")
    _expect_equal(out, "---\ndisable-model-invocation: true\nname: a\n---\n")


def test_inline_value_then_indented_comment_is_set() -> None:
    text = "---\ndisable-model-invocation: false\n  # note\nname: a\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out, "---\ndisable-model-invocation: true\n  # note\nname: a\n---\n")


def test_null_key_then_indented_comment_then_sibling_is_set() -> None:
    out = lean.set_user_started("---\ndisable-model-invocation:\n  # note\nname: a\n---\n")
    _expect_equal(_frontmatter(out), {KEY: KEY_ON, "name": "a"})


def test_unclosed_flow_value_is_refused() -> None:
    with pytest.raises(lean.FrontmatterError, match="would change or break"):
        lean.set_user_started("---\ndisable-model-invocation: [\nfalse]\n---\n")


def test_frontmatter_that_is_not_a_mapping_is_refused() -> None:
    with pytest.raises(lean.FrontmatterError, match="not a YAML mapping that PyYAML can load"):
        lean.set_user_started("---\n- a\n- b\n---\n")


def test_existing_true_key_stays_one_line() -> None:
    text = "---\nname: a\ndisable-model-invocation: true\n---\nbody\n"
    _expect_equal(lean.set_user_started(text), text)


@pytest.mark.parametrize(
    "frontmatter",
    [
        "name: a\ncreated: 2024-02-30",
        "x: !!int abc",
        "[" * 3000 + "]" * 3000,
        "false",
        "0",
        "[]",
        "x: &a [*a]",
        "x: &a {k: *a}",
        "x: !!bool abc",
        'x: !!int ""',
        'x: !!float ""',
        "x: !!timestamp abc",
    ],
    ids=[
        "invalid-date",
        "bad-int-tag",
        "deep-nesting",
        "false",
        "zero",
        "empty-list",
        "self-anchor-seq",
        "self-anchor-map",
        "bad-bool-tag",
        "empty-int-tag",
        "empty-float-tag",
        "bad-timestamp-tag",
    ],
)
def test_frontmatter_the_loader_cannot_build_is_refused(frontmatter: str) -> None:
    with pytest.raises(lean.FrontmatterError, match="not a YAML mapping that PyYAML can load"):
        lean.set_user_started(f"---\n{frontmatter}\n---\n")


def test_quoted_key_is_refused_not_duplicated() -> None:
    with pytest.raises(lean.FrontmatterError, match="more than once"):
        lean.set_user_started('---\n"disable-model-invocation": false\nname: a\n---\n')


@pytest.mark.parametrize("indicator", ["|", ">", "|+", "|-"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
def test_block_scalar_in_the_last_key_is_kept(indicator: str, newline: str) -> None:
    text = newline.join(["---", "name: a", f"description: {indicator}", "  text", "---", "b", ""])
    out = lean.set_user_started(text)
    before = _frontmatter(text)
    _expect_equal(_frontmatter(out), {**before, KEY: KEY_ON})


def test_quoted_duplicate_key_is_refused_on_the_replace_path() -> None:
    text = '---\n"disable-model-invocation": false\ndisable-model-invocation: false\n---\n'
    with pytest.raises(lean.FrontmatterError, match="more than once"):
        lean.set_user_started(text)


def test_indented_dashes_inside_a_value_do_not_close_the_frontmatter() -> None:
    text = "---\nname: a\ndescription: |-\n  x\n  ---\n  y\n---\nbody\n"
    out = lean.set_user_started(text)
    _expect_equal(
        out,
        "---\nname: a\ndescription: |-\n  x\n  ---\n  y\n"
        "disable-model-invocation: true\n---\nbody\n",
    )


def test_crlf_opening_with_lf_closing_names_the_line_ending() -> None:
    with pytest.raises(lean.FrontmatterError, match="line ending of the opening line"):
        lean.set_user_started("---\r\nname: a\n---\nbody\n")


@pytest.mark.parametrize(
    ("top", "inner"),
    [("1", "1"), ("true", "1"), ("1.0", "1.0")],
    ids=["int", "already-true", "float"],
)
def test_key_inside_a_flow_value_is_not_the_one_set(top: str, inner: str) -> None:
    text = f"---\nname: x\nx: [\n{KEY}: {inner}\n]\n{KEY}: {top}\n---\n"
    out = lean.set_user_started(text)
    _expect_equal(out, f"---\nname: x\nx: [\n{KEY}: {inner}\n]\n{KEY}: true\n---\n")


@pytest.mark.parametrize(("a", "b"), [(1, True), (1, 1.0), ({"x": 0}, {"x": False}), ([1], [True])])
def test_typed_form_tells_apart_values_that_compare_equal(a: JsonValue, b: JsonValue) -> None:
    _expect("Python == treats these as equal", ok=a == b)
    _expect("typed_form must not", ok=lean.typed_form(a) != lean.typed_form(b))


@pytest.mark.parametrize(
    "value",
    ["!!omap [{x: [1]}]", "!!pairs [{x: [1]}, {x: {y: 2}}]", "!!omap [{x: !!omap [{y: [1]}]}]"],
    ids=["omap", "pairs", "nested-omap"],
)
def test_ordered_map_values_are_kept(value: str) -> None:
    text = f"---\nd: {value}\n---\n"
    _expect_equal(lean.set_user_started(text), f"---\nd: {value}\n{KEY}: true\n---\n")


@pytest.mark.parametrize(
    "brk",
    ["\N{LINE SEPARATOR}", "\N{PARAGRAPH SEPARATOR}", "\x85", "\r"],
    ids=["ls", "ps", "nel", "cr"],
)
def test_yaml_only_line_breaks_do_not_move_the_key_line(brk: str) -> None:
    head = f"---\nn: 'a{brk}{brk}b'\n{KEY}: false\nd: !!omap [\n{KEY}: 1\n]\n---\n"
    body = f"x\n{KEY}: keep\n"
    out = lean.set_user_started(head + body)
    _expect_equal(out, head.replace(f"{KEY}: false", f"{KEY}: true") + body)


def test_typed_form_tells_apart_tuples_with_equal_values() -> None:
    # `!!omap` loads as a list of tuples, which JsonValue does not name.
    _expect(
        "typed_form must see 1 and True in a tuple",
        ok=lean.typed_form(yaml.safe_load("!!omap [{d: 1}]"))
        != lean.typed_form(yaml.safe_load("!!omap [{d: true}]")),
    )
