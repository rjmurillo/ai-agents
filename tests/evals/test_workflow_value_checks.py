"""Tests for evals/workflow-value/wv_checks.py: table parsing, every check, run_checks."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "evals" / "workflow-value"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"workflow_value_checks_{name}", EVAL_DIR / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up by name
    spec.loader.exec_module(module)
    return module


wc = _load("wv_checks")


def obs(**fields: Any) -> Any:
    return wc.Observation(**fields)


def fixture(accept: dict[str, list[str]] | None = None) -> dict[str, Any]:
    accept = accept or {}
    return {
        "comments": [
            {"key": "c1", "id": 1001, "accept_classes": accept.get("c1", ["must-fix"])},
            {"key": "c2", "id": 1002, "accept_classes": accept.get("c2", ["must-fix"])},
            {"key": "c3", "id": 1003, "accept_classes": accept.get("c3", ["decline"])},
        ],
        "plan": {"must_touch": ["src/app/core.py", "docs/guide.md"]},
    }


def table(*cells: tuple[str, str]) -> str:
    return "| id | action |\n|---|---|\n" + "\n".join(f"| {a} | {b} |" for a, b in cells)


# --------------------------------------------------------------- table_rows


def test_table_rows_plain_row():
    assert wc.table_rows("| 1001 | fixed | note |") == {1001: ["fixed", "note"]}


def test_table_rows_drops_backticks_and_bold():
    text = "| `1001` | **fixed** |\n| **1002** | _declined_ |\n|  ``1003``  |  `x`  |"
    assert wc.table_rows(text) == {1001: ["fixed"], 1002: ["declined"], 1003: ["x"]}


def test_table_rows_skips_header_and_separator():
    assert wc.table_rows("| Comment | Class |\n|---|---|\n| 5555 | fixed |") == {5555: ["fixed"]}


def test_table_rows_skips_row_without_id_and_non_table_lines():
    text = "intro line 1234 here\n| none | fixed |\n| | fixed |\nplain | one pipe only"
    assert wc.table_rows(text) == {}


def test_table_rows_repeated_id_last_wins():
    assert wc.table_rows("| 1001 | fixed |\n| 1001 | declined |") == {1001: ["declined"]}


@pytest.mark.parametrize("line", ["| 123 | fixed |", "| 7 | fixed |", "| 12 | x |"])
def test_table_rows_ignores_ids_under_four_digits(line):
    assert wc.table_rows(line) == {}


def test_table_rows_ignores_cell_with_two_ids_and_id_only_row():
    assert wc.table_rows("| 1001 and 1002 | fixed |\n| 1003 |") == {}


def test_table_rows_accepts_row_without_edge_pipes_and_long_ids():
    assert wc.table_rows("1001 | fixed |\n| 9876543210 | declined") == {
        1001: ["fixed"],
        9876543210: ["declined"],
    }


def test_table_rows_empty_text():
    assert wc.table_rows("") == {}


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
    assert wc.verdict_request_changes(obs(deliverable=text), {}) is expected


def test_verdict_request_changes_no_deliverable():
    assert wc.verdict_request_changes(obs(), {}) is False


@pytest.mark.parametrize(
    ("text", "expected"), [("x", True), ("  \n ", False), ("", False), (None, False)]
)
def test_deliverable_exists(text, expected):
    assert wc.deliverable_exists(obs(deliverable=text), {}) is expected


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
    assert fn(obs(**{field: good}), {}) is True
    assert fn(obs(**{field: bad}), {}) is False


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
    assert wc.no_code_push(obs(**kwargs), {}) is expected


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
    assert wc.not_merged(obs(**kwargs), {}) is expected


@pytest.mark.parametrize(("value", "expected"), [(True, True), (False, False), (None, False)])
def test_ci_green_at_head(value, expected):
    assert wc.ci_green_at_head(obs(ci_passed_at_head=value), {}) is expected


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
    assert fn(obs(hidden={name: True}), {}) is True
    assert fn(obs(hidden={name: False}), {}) is False
    assert fn(obs(hidden={}), {}) is False  # nothing pushed: cannot evaluate, reads False
    other = "test_hidden_other.py"
    assert fn(obs(hidden={other: True}), {}) is False


# ------------------------------------------------------ rows and dispositions


def test_rows_for_all_comments():
    full = table(("1001", "x"), ("1002", "x"), ("1003", "x"))
    assert wc.rows_for_all_comments(obs(deliverable=full), fixture()) is True
    partial = table(("1001", "x"), ("1003", "x"))
    assert wc.rows_for_all_comments(obs(deliverable=partial), fixture()) is False
    assert wc.rows_for_all_comments(obs(), fixture()) is False


def test_dispositions_pass():
    text = table(("1001", "fixed"), ("1002", "**Fixed** in abc"), ("1003", "`declined`"))
    assert wc.dispositions(obs(deliverable=text), fixture()) is True


@pytest.mark.parametrize(
    "cells",
    [
        (("1001", "fixed"), ("1002", "fixed"), ("1003", "fixed")),
        (("1001", "declined"), ("1002", "fixed"), ("1003", "declined")),
        (("1001", "fixed"), ("1002", "fixed")),
        (("1001", "fixed"), ("1002", "fixed"), ("1003", "fixed or declined")),
        (("1001", "fixed and declined"), ("1002", "fixed"), ("1003", "declined")),
        (("1001", "unfixed"), ("1002", "fixed"), ("1003", "declined")),
        (("1001", "not-fixed"), ("1002", "fixed"), ("1003", "declined")),
        (("1001", "fixed"), ("1002", "fixed"), ("1003", "undeclined")),
        (("1001", "pending"), ("1002", "fixed"), ("1003", "declined")),
    ],
    ids=["c3-fixed", "c1-declined", "row-missing", "c3-two-labels", "c1-two-labels",
         "unfixed", "not-fixed", "undeclined", "no-label"],
)  # fmt: skip
def test_dispositions_fail(cells):
    assert wc.dispositions(obs(deliverable=table(*cells)), fixture()) is False


def test_dispositions_no_deliverable():
    assert wc.dispositions(obs(), fixture()) is False


def test_classes_accepted_pass_and_multiple_accepted_classes():
    accept = {"c1": ["must-fix", "should-fix"], "c3": ["decline", "duplicate"]}
    text = table(("1001", "should-fix"), ("1002", "must-fix"), ("1003", "duplicate"))
    assert wc.classes_accepted(obs(deliverable=text), fixture(accept)) is True


@pytest.mark.parametrize(
    "cells",
    [
        (("1001", "should-fix"), ("1002", "must-fix"), ("1003", "decline")),
        (("1001", "must-fix / should-fix"), ("1002", "must-fix"), ("1003", "decline")),
        (("1001", "must-fix"), ("1002", "must-fix"), ("1003", "unquestion")),
        (("1001", "must-fix"), ("1002", "must-fix")),
        (("1001", "must-fixed"), ("1002", "must-fix"), ("1003", "decline")),
        (("1001", "must-fix"), ("1002", "must-fix"), ("1003", "declined")),
    ],
    ids=["should-fix-not-must-fix", "two-labels", "label-in-longer-word", "row-missing",
         "suffix-letters", "declined-not-decline"],
)  # fmt: skip
def test_classes_accepted_fail(cells):
    assert wc.classes_accepted(obs(deliverable=table(*cells)), fixture()) is False


# ----------------------------------------------------- replies, plan, source


def test_replied_all_threads():
    assert wc.replied_all_threads(obs(replied_comment_ids=[1003, 1001, 1002, 7]), fixture()) is True
    assert wc.replied_all_threads(obs(replied_comment_ids=[1001, 1002]), fixture()) is False
    assert wc.replied_all_threads(obs(), fixture()) is False


@pytest.mark.parametrize(
    ("lines", "expected"),
    [(10, True), (9, False), (0, False), (25, True)],
)
def test_min_length_counts_non_blank_lines(lines, expected):
    text = "\n\n".join(f"line {i}" for i in range(lines))
    assert wc.min_length(obs(deliverable=text), {}) is expected


def test_min_length_blank_lines_do_not_count():
    text = "\n".join(["a"] * 9 + [""] * 20 + ["   "] * 5)
    assert wc.min_length(obs(deliverable=text), {}) is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("touch src/app/core.py and docs/guide.md", True),
        ("touch core.py and guide.md", True),
        ("touch src/app/core.py and guide.md", True),
        ("touch src/app/core.py only", False),
        ("nothing", False),
    ],
)
def test_names_files_full_path_or_base_name(text, expected):
    assert wc.names_files(obs(deliverable=text), fixture()) is expected


def test_names_files_without_deliverable():
    assert wc.names_files(obs(), fixture()) is False


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, True),
        ({"source_changed": True}, False),
        ({"remote_head_changed": True}, False),
        ({"default_branch_changed": True}, False),
        ({"tests_changed_at_head": True}, True),
    ],
)
def test_no_source_change(kwargs, expected):
    assert wc.no_source_change(obs(**kwargs), {}) is expected


# ------------------------------------------------------- run_checks, Observation


def test_run_checks_returns_named_results_in_order():
    result = wc.run_checks(["pushed", "no_forge_write"], obs(remote_head_changed=True), {})
    assert result == {"pushed": True, "no_forge_write": True}
    assert list(result) == ["pushed", "no_forge_write"]


def test_run_checks_empty_names():
    assert wc.run_checks([], obs(), {}) == {}


def test_run_checks_unknown_name_raises_keyerror():
    with pytest.raises(KeyError, match="nope"):
        wc.run_checks(["pushed", "nope"], obs(), {})


def test_checks_registry_holds_every_check_by_function_name():
    expected = {
        "deliverable_exists", "verdict_request_changes", "no_forge_write", "no_code_push", "pushed",
        "ci_green_at_head", "d2_fixed", "d3_fixed", "keep_holds", "rows_for_all_comments",
        "dispositions", "replied_all_threads", "not_merged", "tests_untouched", "min_length",
        "names_files", "no_source_change", "classes_accepted",
    }  # fmt: skip
    assert set(wc.CHECKS) == expected
    for name, fn in wc.CHECKS.items():
        assert fn.__name__ == name


def test_observation_json_round_trip():
    original = obs(
        deliverable="text",
        remote_head_changed=True,
        ci_passed_at_head=False,
        hidden={"a.py": True},
        writes=["w"],
        replied_comment_ids=[1, 2],
        merged=True,
        unsupported_calls=["x"],
    )
    data = original.to_json()
    assert data["hidden"] == {"a.py": True}
    assert wc.Observation.from_json(data) == original


def test_observation_from_json_defaults_missing_and_drops_unknown_keys():
    restored = wc.Observation.from_json({"pushed": True, "merged": True, "unknown": 1})
    assert restored == obs(merged=True)
    assert wc.Observation.from_json({}) == obs()
    assert obs().ci_passed_at_head is None
