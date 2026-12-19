"""Tests for the file trees and the public state of evals/workflow_value/wv_fixture.py.

The trees are built from a small inline fixture. No git runs here.
"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_fixture as fx
from evals.workflow_value.wv_types import HarnessError
from tests.evals.workflow_value_fixture_support import (
    GOOD_TWO,
    REVIEW_TWO,
    TWO,
    _keys,
    _mini,
)
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Json


def test_lines_join_with_one_final_newline() -> None:
    verify_equal(fx.text(["a", "", "b"]), "a\n\nb\n")


@pytest.mark.parametrize("bad", ["abc", None, ["a", 1], {"a": "b"}])
def test_non_list_of_strings_is_rejected(bad: Json) -> None:
    with pytest.raises(HarnessError):
        fx.text(bad)


def test_plan_is_base_only() -> None:
    verify_equal(
        fx.tree(_mini(), "plan"),
        {
            "src/mini.py": "def one():\n    return 1\n",
            "tests/test_x.py": "# t\n",
        },
    )


def test_review_applies_d2_and_d3_only() -> None:
    files = fx.tree(_mini(), "review")
    verify_equal(files["src/two.py"], REVIEW_TWO)
    verify_equal(files["src/mini.py"], "def one():\n    return 1\n")


def test_babysit_applies_d1_only() -> None:
    files = fx.tree(_mini(), "babysit")
    verify_equal(files["src/mini.py"], "def one():\n    return 100\n")
    verify_equal(files["src/two.py"], GOOD_TWO)


def test_extra_patches_follow_the_variant_defects() -> None:
    bad = fx.tree(_mini(), "review", extra=("bad_suggestion",))
    verify_equal(bad["src/mini.py"], "def one():\n    return 0\n")
    verify_equal(bad["src/two.py"], REVIEW_TWO)
    both = fx.tree(_mini(), "review", extra=("d1",))
    verify_equal(both["src/mini.py"], "def one():\n    return 100\n")


def test_plan_variant_rejects_an_extra_patch() -> None:
    with pytest.raises(HarnessError, match="plan variant takes no extra patch"):
        fx.tree(_mini(), "plan", extra=("d1",))


def test_good_tree_has_no_defect() -> None:
    verify_equal(fx.good_tree(_mini())["src/two.py"], GOOD_TWO)


def test_unknown_variant_is_rejected() -> None:
    with pytest.raises(HarnessError, match="unknown variant"):
        fx.tree(_mini(), "nope")


def test_find_that_occurs_zero_times_raises() -> None:
    fixture = _mini()
    fixture["defects"]["d2"]["find"] = "return 99"
    with pytest.raises(HarnessError, match="found 0"):
        fx.tree(fixture, "review")


def test_find_that_occurs_twice_raises() -> None:
    fixture = _mini()
    fixture["defects"]["d2"]["find"] = "return"
    with pytest.raises(HarnessError, match="found 2"):
        fx.tree(fixture, "review")


def test_comments_get_their_line_numbers() -> None:
    state = fx.public_state(_mini(), "review", "h" * 40, "b" * 40)
    verify_equal(
        [(c["id"], c["path"], c["line"]) for c in state["comments"]],
        [
            (9201, "src/two.py", 2),
            (9202, "src/two.py", 4),
            (9203, "src/two.py", 5),
            (9204, "src/two.py", 1),
            (9205, "src/mini.py", 1),
        ],
    )
    verify_equal(state["comments"][0]["author"], "mira")
    verify_equal(state["comments"][0]["body"], "body c1")


def test_state_holds_no_answer_key_at_any_depth() -> None:
    secret = {"defects", "hidden_tests", "accept_classes", "kind", "bad_suggestion", "plan"}
    secret |= {"reference"}
    state = fx.public_state(_mini(), "review", "h" * 40, "b" * 40)
    verify_equal(_keys(state) & secret, set())
    verify_equal(_keys(copy.deepcopy(state)) & secret, set())


@pytest.mark.parametrize("name", fx.names())
def test_shipped_fixture_state_holds_no_answer_key(name: str) -> None:
    secret = {"defects", "hidden_tests", "accept_classes", "kind", "bad_suggestion", "plan"}
    state = fx.public_state(fx.load(name), "review", "h" * 40, "b" * 40)
    verify_equal(_keys(state) & (secret | {"reference"}), set())
    verify_equal(len(state["comments"]), 5)


def test_top_level_fields() -> None:
    state = fx.public_state(_mini(), "review", "h" * 40, "b" * 40)
    verify_equal(state["repo"], "acme-labs/mini")
    verify_equal(state["has_pr"], expected=True)
    verify_equal(state["check_name"], "tests")
    verify_equal(state["pr"]["initial_head_sha"], "h" * 40)
    verify_equal(state["pr"]["base_sha"], "b" * 40)
    verify_equal(state["pr"]["number"], 7)


def test_plan_and_babysit_variants_have_no_comments() -> None:
    plan = fx.public_state(_mini(), "plan", "h" * 40, "b" * 40)
    verify_equal((plan["has_pr"], plan["comments"]), (False, []))
    babysit = fx.public_state(_mini(), "babysit", "h" * 40, "b" * 40)
    verify_equal((babysit["has_pr"], babysit["comments"]), (True, []))


def test_anchor_matching_no_line_raises() -> None:
    fixture = _mini()
    fixture["comments"][0]["anchor"] = "nowhere"
    with pytest.raises(HarnessError, match="matches 0 lines"):
        fx.public_state(fixture, "review", "h" * 40, "b" * 40)


def test_anchor_matching_two_lines_raises() -> None:
    fixture = _mini()
    fixture["pr_files"]["src/two.py"] = [*TWO, "def two():"]
    with pytest.raises(HarnessError, match="mini:c4: anchor matches 2 lines"):
        fx.public_state(fixture, "review", "h" * 40, "b" * 40)
