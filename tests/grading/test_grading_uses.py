"""What counts as the code of a test when no run can speak for it."""

from __future__ import annotations

import pytest

from scripts.grading.uses import code_of
from tests.lib.expectations import expect, expect_equal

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


class Shared:
    def test_shared(self):
        assert OTHER


class TestGroup(Shared):
    size = 1

    def test_rule(self, given):
        assert given.run(self.size) == WANT

    def test_neighbour(self):
        assert helper()


def test_plain():
    assert OTHER
"""
RULE, NEIGHBOUR = "TestGroup::test_rule", "TestGroup::test_neighbour"
SHARED, PLAIN = "TestGroup::test_shared", "test_plain"
TESTS = {RULE, NEIGHBOUR, SHARED, PLAIN}
GROUP = TESTS - {PLAIN}


@pytest.mark.parametrize(
    ("old", "new", "changed"),
    [
        ("== WANT", "!= WANT", {RULE}),
        ("LIMIT = 3", "LIMIT = 4", TESTS),
        ('WANT["b"] = 4', 'WANT["b"] = 5', TESTS),
        ("gate.make()", "gate.fake()", {RULE}),
        ("from app import gate", "from tests import gate", {RULE}),
        ("size = 1", "size = 2", GROUP),
        ("class TestGroup(", "@pytest.mark.skip\nclass TestGroup(", GROUP),
        ("assert OTHER\n\n\nclass", "pass\n\n\nclass", GROUP),
        ("OTHER = 5", "OTHER = 6", {*GROUP, PLAIN}),
        ("assert helper()", "pass", {NEIGHBOUR}),
        ("    yield", "    yield 1", TESTS),
    ],
)
def test_an_edit_counts_for_each_test_that_it_reaches(
    old: str, new: str, changed: set[str]
) -> None:
    expect_equal(SOURCE.count(old), 1)

    after = SOURCE.replace(old, new)

    expect_equal({name for name in TESTS if code_of(SOURCE, name) != code_of(after, name)}, changed)


@pytest.mark.parametrize(
    "more",
    [
        "pytestmark = []",
        "from tests.lib import *",
        "def setup_function():\n    pass",
        "def pytest_generate_tests(metafunc):\n    pass",
        "test_plain = None",
        "del test_plain",
        "test_plain.__test__ = False",
        "def test_plain():\n    pass",
        "if gate:\n    def test_plain():\n        pass",
        "try:\n    OTHER = 6\nfinally:\n    pass",
        "gate.patch()",
    ],
)
def test_new_code_that_acts_on_a_test_counts(more: str) -> None:
    expect(code_of(SOURCE, PLAIN) != code_of(f"{SOURCE}\n\n{more}\n", PLAIN), more)


@pytest.mark.parametrize(
    "more",
    [
        "# a comment",
        "import json",
        "MORE = 7",
        "def test_new(given):\n    assert given",
        "class TestNew:\n    def test_plainer(self):\n        pass",
        "if TYPE_CHECKING:\n    from pathlib import Path",
    ],
)
def test_new_code_that_no_old_test_reaches_does_not_count(more: str) -> None:
    after = f"{SOURCE}\n\n{more}\n"

    expect_equal([name for name in TESTS if code_of(SOURCE, name) != code_of(after, name)], [])


def test_a_test_that_calls_another_one_uses_it() -> None:
    source = "def test_a():\n    assert 1\n\n\ndef test_b():\n    test_a()\n"

    expect(code_of(source, "test_b") != code_of(source.replace("1", "2"), "test_b"), "not seen")


def test_a_text_that_does_not_parse_has_no_code() -> None:
    expect_equal(code_of("def test_(", "test_"), None)
