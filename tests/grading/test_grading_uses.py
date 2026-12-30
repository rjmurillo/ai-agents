"""What counts as the code of a test when no run can speak for it."""

from __future__ import annotations

import pytest

from scripts.grading.uses import code_of, helper_acts, modules_of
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
        "nope = pytest.importorskip('nope')",
        "SEEN = OTHER.update(a=1)",
        "if gate:\n    OTHER = 6",
        "if gate.patch():\n    MORE = 1",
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
        "def setup_repo():\n    pass",
        "__all__ = []",
    ],
)
def test_new_code_that_no_old_test_reaches_does_not_count(more: str) -> None:
    after = f"{SOURCE}\n\n{more}\n"

    expect_equal([name for name in TESTS if code_of(SOURCE, name) != code_of(after, name)], [])


SKIPPED = """\
import pytest
from app.gate import should_run

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.skipif(True, reason="not here")
def test_skipped(tmp_path: Path):
    assert should_run([])


class TestGroup:
    def test_inside(self):
        assert self.size
"""


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("import should_run", "import GATE, should_run"),
        ("class", '@pytest.mark.skipif(False, reason="x")\ndef test_new():\n    pass\n\n\nclass'),
        ("import pytest", "import json\nimport pytest"),
        ("Path\n\n", "Path\n    from collections.abc import Iterator\n\n"),
        ("class", 'MORE = Path("x").resolve()\nLINE = "not here".join("a")\n\n\nclass'),
    ],
)
def test_an_edit_for_another_test_does_not_count(old: str, new: str) -> None:
    after = SKIPPED.replace(old, new, 1)

    expect_equal(code_of(after, "test_skipped"), code_of(SKIPPED, "test_skipped"))


def test_code_that_leaves_the_class_counts() -> None:
    inside, outside = f"{SKIPPED}\n    size = 1\n", f"{SKIPPED}\n\nsize = 1\n"

    name = "TestGroup::test_inside"
    expect(code_of(inside, name) != code_of(outside, name), "the class is not seen")


def test_a_constant_that_changes_a_class_of_the_file_counts() -> None:
    source = "class Conf:\n    pass\n\n\ndef test_a():\n    assert Conf.size\n"

    expect(code_of(source, "test_a") != code_of(f"{source}\nOLD = Conf.put(2)\n", "test_a"), "no")


def test_a_byte_order_mark_hides_nothing() -> None:
    marked, red = f"\ufeff{SKIPPED}", "assert should_run([])"

    expect(
        code_of(marked, "test_skipped") != code_of(marked.replace(red, "pass"), "test_skipped"),
        "the edit is not seen",
    )


def test_a_test_that_calls_another_one_uses_it() -> None:
    source = "def test_a():\n    assert 1\n\n\ndef test_b():\n    test_a()\n"

    expect(code_of(source, "test_b") != code_of(source.replace("1", "2"), "test_b"), "not seen")


def test_each_edit_of_a_text_that_does_not_parse_counts() -> None:
    expect(code_of("def test_(", "test_") != code_of("def test_(a", "test_"), "not seen")


HELPER = """\
import pytest
from app import low


@pytest.fixture(name="given")
def _given():
    return 1


class Tool:
    def test_drive(self):
        return low.LOW
"""


@pytest.mark.parametrize(
    ("old", "new", "acts"),
    [
        ("return 1", "return 2", True),
        ("low.LOW", "1", True),
        ("from app import low", "from tests import low", True),
        ("import pytest", "import json\nimport pytest", False),
        ("import pytest", "import pytest\nfrom tests import json", True),
        ("class", "def more():\n    pass\n\n\nclass", False),
        ("class", "SIZE = 1\n\n\nclass", True),
    ],
)
def test_an_edit_of_a_helper_counts_when_the_test_can_reach_it(
    old: str, new: str, *, acts: bool
) -> None:
    source = (
        "import json\nfrom tests.helpers import Tool, _given\n\nSIZE = 1\n\n\n"
        "def test_a(given):\n    assert Tool().test_drive() == json.dumps([given, SIZE])\n"
    )

    expect_equal(helper_acts(source, "test_a", HELPER, HELPER.replace(old, new)), acts)


def test_only_an_import_names_a_module() -> None:
    source = "# far\nimport a.b\nfrom . import near\nfrom .c import d as e\n\nfar.x\n"

    expect_equal(modules_of(source), {"", "b", "near", "c", "d"})
