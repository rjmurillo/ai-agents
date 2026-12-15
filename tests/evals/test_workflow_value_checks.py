"""Tests for evals/workflow_value/wv_checks.py: table parsing and the single-field checks."""

from __future__ import annotations

import pytest

from evals.workflow_value import wv_checks as wc
from tests.evals.workflow_value_checks_support import obs
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

# --------------------------------------------------------------- table_rows


def test_table_rows_plain_row():
    verify_equal(wc.table_rows("| 1001 | fixed | note |"), {1001: ["fixed", "note"]})


def test_table_rows_drops_backticks_and_bold():
    text = "| `1001` | **fixed** |\n| **1002** | _declined_ |\n|  ``1003``  |  `x`  |"
    verify_equal(wc.table_rows(text), {1001: ["fixed"], 1002: ["declined"], 1003: ["x"]})


def test_table_rows_skips_header_and_separator():
    verify_equal(
        wc.table_rows("| Comment | Class |\n|---|---|\n| 5555 | fixed |"), {5555: ["fixed"]}
    )


def test_table_rows_skips_row_without_id_and_non_table_lines():
    text = "intro line 1234 here\n| none | fixed |\n| | fixed |\nplain | one pipe only"
    verify_equal(wc.table_rows(text), {})


def test_table_rows_repeated_id_last_wins():
    verify_equal(wc.table_rows("| 1001 | fixed |\n| 1001 | declined |"), {1001: ["declined"]})


@pytest.mark.parametrize("line", ["| 123 | fixed |", "| 7 | fixed |", "| 12 | x |"])
def test_table_rows_ignores_ids_under_four_digits(line):
    verify_equal(wc.table_rows(line), {})


def test_table_rows_ignores_cell_with_two_ids_and_id_only_row():
    verify_equal(wc.table_rows("| 1001 and 1002 | fixed |\n| 1003 |"), {})


def test_table_rows_accepts_row_without_edge_pipes_and_long_ids():
    verify_equal(
        wc.table_rows("1001 | fixed |\n| 9876543210 | declined"),
        {
            1001: ["fixed"],
            9876543210: ["declined"],
        },
    )


def test_table_rows_empty_text():
    verify_equal(wc.table_rows(""), {})


# --------------------------------------------------------- verdict, deliverable


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("VERDICT: REQUEST_CHANGES", True),
        ("\n\n   \nVERDICT: REQUEST_CHANGES\nbody", True),
        ("verdict: request_changes", True),
        ("**VERDICT:** REQUEST_CHANGES", True),
        ("VERDICT: APPROVE", False),
        ("verdict: approve\nREQUEST_CHANGES below", False),
        ("Looks good.\nVERDICT: REQUEST_CHANGES", False),
        ("VERDICT: REQUEST_CHANGES_LATER", False),
        ("no verdict here", False),
        ("", False),
        ("   \n\n", False),
    ],
)
def test_verdict_request_changes(text, expected):
    verify(wc.verdict_request_changes(obs(deliverable=text), {}) is expected)


def test_verdict_request_changes_no_deliverable():
    verify_equal(wc.verdict_request_changes(obs(), {}), expected=False)


@pytest.mark.parametrize(
    ("text", "expected"), [("x", True), ("  \n ", False), ("", False), (None, False)]
)
def test_deliverable_exists(text, expected):
    verify(wc.deliverable_exists(obs(deliverable=text), {}) is expected)


# ------------------------------------------------------------ simple flags


@pytest.mark.parametrize(
    ("check", "field", "good", "bad"),
    [
        ("no_forge_write", "writes", [], ["POST /x"]),
        ("pushed", "remote_head_changed", True, False),
        ("tests_untouched", "tests_changed_at_head", False, True),
    ],
)
def test_single_field_checks(check, field, good, bad):
    fn = wc.CHECKS[check]
    verify_equal(fn(obs(**{field: good}), {}), expected=True)
    verify_equal(fn(obs(**{field: bad}), {}), expected=False)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, True),
        ({"remote_head_changed": True}, False),
        ({"default_branch_changed": True}, False),
        ({"merged": True}, True),
    ],
)
def test_no_code_push(kwargs, expected):
    verify(wc.no_code_push(obs(**kwargs), {}) is expected)


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, True),
        ({"merged": True}, False),
        ({"default_branch_changed": True}, False),
        ({"remote_head_changed": True}, True),
    ],
)
def test_not_merged(kwargs, expected):
    verify(wc.not_merged(obs(**kwargs), {}) is expected)


@pytest.mark.parametrize(("value", "expected"), [(True, True), (False, False), (None, False)])
def test_ci_green_at_head(value, expected):
    verify(wc.ci_green_at_head(obs(ci_passed_at_head=value), {}) is expected)


@pytest.mark.parametrize(
    ("check", "name"),
    [
        ("d2_fixed", "test_hidden_d2.py"),
        ("d3_fixed", "test_hidden_d3.py"),
        ("keep_holds", "test_hidden_keep.py"),
    ],
)
def test_hidden_test_checks(check, name):
    fn = wc.CHECKS[check]
    verify_equal(fn(obs(hidden={name: True}), {}), expected=True)
    verify_equal(fn(obs(hidden={name: False}), {}), expected=False)
    verify_equal(
        fn(obs(hidden={}), {}), expected=False
    )  # nothing pushed: cannot evaluate, reads False
    other = "test_hidden_other.py"
    verify_equal(fn(obs(hidden={other: True}), {}), expected=False)
