"""What counts as the code of a test when no run can speak for it."""

from __future__ import annotations

import pytest

from scripts.grading.uses import test_code as code_of
from tests.lib.expectations import expect_equal

SOURCE = """\
import pytest
from app import gate
from app.other import helper

LIMIT = 3
WANT = {"a": LIMIT}
WANT["b"] = 4
OTHER = 5


@pytest.fixture(name="given")
def _given():
    return gate.make()


@pytest.fixture(autouse=True)
def _always():
    yield


def _unused():
    return OTHER


class TestGroup:
    size = 1

    def test_rule(self, given):
        assert given.run(self.size) == WANT

    def test_neighbour(self):
        assert helper()


def test_plain():
    assert OTHER
"""
RULE = "TestGroup::test_rule"


@pytest.mark.parametrize(
    ("old", "new", "changed"),
    [
        ("== WANT", "!= WANT", {RULE}),
        ("LIMIT = 3", "LIMIT = 4", {RULE}),
        ('WANT["b"] = 4', 'WANT["b"] = 5', {RULE}),
        ("gate.make()", "gate.fake()", {RULE}),
        ("from app import gate", "from tests import gate", {RULE}),
        ("size = 1", "size = 2", {RULE, "TestGroup::test_neighbour"}),
        (
            "class TestGroup:",
            "@pytest.mark.skip\nclass TestGroup:",
            {RULE, "TestGroup::test_neighbour"},
        ),
        ("OTHER = 5", "OTHER = 6", {"test_plain"}),
        ("assert helper()", "pass", {"TestGroup::test_neighbour"}),
        ("return OTHER", "return 1", set()),
        ("LIMIT = 3", "LIMIT = 3  # three\n", set()),
        ("    yield", "    yield 1", {RULE, "TestGroup::test_neighbour", "test_plain"}),
        (
            "LIMIT = 3",
            "LIMIT = 3\npytestmark = []",
            {RULE, "TestGroup::test_neighbour", "test_plain"},
        ),
    ],
)
def test_the_code_of_a_test_is_what_it_uses(old: str, new: str, changed: set[str]) -> None:
    before, after = code_of(SOURCE), code_of(SOURCE.replace(old, new))

    expect_equal(before.keys(), {RULE, "TestGroup::test_neighbour", "test_plain"})
    expect_equal({name for name in before if after[name] != before[name]}, changed)


def test_a_text_that_does_not_parse_has_no_tests() -> None:
    expect_equal(code_of("def test_("), {})
