"""Tests for the one-shot case rules (issue #8331)."""

from __future__ import annotations

import ast
from itertools import starmap
from typing import TYPE_CHECKING

import pytest

from scripts.oneshot_cases import rules, suite
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.oneshot_cases.rules import Record

PATH = "tests/test_tool.py"
FIXED = "def load(path, strict=False):\n    raise ValueError('bad header in file')\n"
NEW = suite.NodeId(PATH, "", "test_new")
SUITE = "class TestA:\n" + "".join(
    f"    def test_{name}(self):\n        assert load(path)\n" for name in "abcd"
)
FAILED = "assert 1 == 0"


def shown(text: str = "load path", visible: str = "") -> rules.Shown:
    tests = {PATH: visible} if visible else {}
    return rules.Shown(text, tests, frozenset(suite.defined_names(FIXED)), FIXED)


def reason(body: str, reviewed: str = FAILED, seen: rules.Shown | None = None) -> str | None:
    return rules.unfair_reason(NEW, f"def test_new():\n    {body}\n", reviewed, seen or shown())


def test_a_behavior_failure_on_known_names_is_fair() -> None:
    expect_equal(reason("assert load(path) == 0"), None)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("ImportError: cannot import name 'x'", "interface"),
        ("AttributeError: module has no attribute 'x'", "interface"),
        ("TypeError: load() got an unexpected keyword argument 'strict'", "interface"),
        ("error: failed on setup", "interface"),
        ("fixture 'x' not found", "interface"),
        ("TypeError: '<' not supported between instances of 'str' and 'int'", None),
        ("AttributeError: 'NoneType' object has no attribute 'get'", None),
    ],
)
def test_only_a_failure_on_an_interface_is_unfair(message: str, expected: str | None) -> None:
    expect_equal(reason("assert load(path) == 0", message), expected)


@pytest.mark.parametrize(
    "head",
    [
        "@pytest.mark.parametrize('x', [tool.strict])\ndef test_other(x):\n    pass\n",
        "from tool import strict\n",
        "class TestB:\n    value = tool.strict\n",
        "def helper(x=tool.strict):\n    pass\n",
        "try:\n    from tool import strict\nexcept ImportError:\n    pass\n",
        "if tool.strict:\n    pass\n",
    ],
)
def test_an_unseen_name_at_import_time_spoils_the_file(head: str) -> None:
    source = head + "def test_new():\n    assert load(path)\n"
    expect_equal(rules.unfair_reason(NEW, source, "assert 0", shown()), "hidden-import")


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("assert load(path, strict=True) == 0", "hidden-name"),
        ("monkeypatch.setattr('tool.strict', 1)", "hidden-name"),
        ("assert 'bad header' in str(load(path))", "hidden-text"),
        ("pytest.raises(ValueError, load, path, match='bad header')", "hidden-text"),
        ("strict = load(path); assert strict == 0", None),
    ],
)
def test_a_test_may_need_only_what_the_solver_can_see(body: str, expected: str | None) -> None:
    expect_equal(reason(body), expected)


def test_a_test_inside_a_block_does_not_spoil_the_file() -> None:
    source = (
        "if True:\n    def test_other():\n        tool.strict\ndef test_new():\n    assert load\n"
    )
    expect_equal(rules.unfair_reason(NEW, source, "assert 0", shown()), None)


OTHER = "class A:\n    TEXT = 'load path'\n"
NAMED = "def test_new():\n    assert TEXT in load()\n"
USES = "def test_new():\n    assert B.TEXT in load()\n"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("TEXT = 'bad header'\ndef test_new():\n    assert TEXT in load(path)\n", "hidden-text"),
        ("TEXT: str = 'bad header'\ndef test_new():\n    load(match=TEXT)\n", "hidden-text"),
        ("def test_new():\n    text = 'bad header'\n    assert load() == text\n", "hidden-text"),
        (
            "class A:\n    T = 'bad header'\ndef test_new():\n    assert A.T in load()\n",
            "hidden-text",
        ),
        (
            f"TEXT = 'bad header'\n{OTHER}def test_new():\n    assert TEXT in load()\n",
            "hidden-text",
        ),
        (f"TEXT = 'bad header'\n{OTHER}def test_new():\n    load(match=TEXT)\n", "hidden-text"),
        (
            f"if load:\n    TEXT = 'bad header'\nelse:\n    TEXT = 'load path'\n{NAMED}",
            "hidden-text",
        ),
        (f"try:\n    TEXT = 'bad header'\nexcept OSError:\n    pass\n{NAMED}", "hidden-text"),
        (f"class B:\n    if load:\n        TEXT = 'bad header'\n{USES}", "hidden-text"),
        (f"def test_other():\n    TEXT = 'bad header'\n{NAMED}", None),
        (f"{OTHER}class B:\n    TEXT = 'bad header'\n{USES}", "hidden-text"),
        (f"class B:\n    TEXT = 'bad header'\n{OTHER}{USES}", "hidden-text"),
        ("TEXT = 'load path'\ndef test_new():\n    assert TEXT in load(path)\n", None),
        ("TEXT = 'bad header'\ndef test_new():\n    assert load(path)\n", None),
        ("def test_new():\n    text = load('bad header')\n    assert text\n", None),
    ],
)
def test_an_expected_text_behind_a_name_counts(source: str, expected: str | None) -> None:
    expect_equal(rules.unfair_reason(NEW, source, FAILED, shown()), expected)


def test_a_test_the_solver_already_sees_is_a_changed_expectation() -> None:
    visible = shown(visible="def test_new():\n    assert load(path) == 1\n")
    expect_equal(reason("assert load(path) == 0", seen=visible), "changed-expectation")


def test_shown_message_text_is_fair() -> None:
    seen = shown(text="load path bad header")
    expect_equal(reason("assert 'bad header' in str(load(path))", seen=seen), None)


@pytest.mark.parametrize(
    "source",
    [
        "def go():\n    return load(strict=1)\ndef test_new():\n    assert go()\n",
        "def ready():\n    return load(strict=1)\ndef test_new(ready):\n    assert ready\n",
    ],
)
def test_names_are_read_through_a_helper_and_a_fixture(source: str) -> None:
    names, _ = suite.names_and_texts(source, NEW)
    expect("strict" in names, f"{names} lacks the name the helper uses")


def test_a_recursive_helper_ends() -> None:
    source = "def go():\n    return go()\ndef test_new():\n    assert go()\n"
    expect_equal(suite.names_and_texts(source, NEW)[0], {"go"})


def test_local_variables_of_the_fix_are_not_names_a_test_needs() -> None:
    source = "LIMIT = 1\ndef load(path):\n    count = LIMIT\n    return count\n"
    expect_equal(suite.defined_names(source), {"LIMIT", "load", "path"})


def key(name: str) -> str:
    return f"tests.test_tool.TestA::test_{name}"


def test_each_outcome_lands_in_one_bucket() -> None:
    gold = {key(name): rules.PASSED for name in "abc"} | {key("d"): "assert 0"}
    reviewed = {key("a"): "assert 0", key("b"): rules.PASSED}
    seen = shown(visible="class TestA:\n    def test_b(self):\n        pass\n")
    chosen = rules.select_hidden(gold, reviewed, {PATH: SUITE}, seen)
    expect_equal((chosen.hidden, chosen.regression), ([key("a")], [key("b")]))
    expect_equal(dict(chosen.dropped), {"not-run-on-reviewed": 1})


def test_a_passing_test_the_solver_never_sees_is_not_a_regression_test() -> None:
    outcomes = {key("b"): rules.PASSED}
    chosen = rules.select_hidden(outcomes, outcomes, {PATH: SUITE}, shown())
    expect_equal((chosen.hidden, chosen.regression), ([], []))


@pytest.mark.parametrize(
    ("classname", "expected"),
    [
        ("tests.test_tool.TestA", suite.NodeId(PATH, "TestA", "test_a")),
        ("tests.test_tool", suite.NodeId(PATH, "", "test_a")),
        ("tests.test_tool_extra", None),
    ],
)
def test_a_junit_name_finds_its_file(classname: str, expected: suite.NodeId | None) -> None:
    expect_equal(suite.parse_test_id(classname, "test_a[x::y]", [PATH]), expected)


def test_a_folder_with_the_name_of_a_test_file_keeps_its_own_tests() -> None:
    inner = "tests/test_tool/test_edges.py"
    for paths in ([PATH, inner], [inner, PATH]):
        found = suite.parse_test_id("tests.test_tool.test_edges", "test_a", paths)
        expect_equal(found, suite.NodeId(inner, "", "test_a"))


def test_a_test_inside_a_block_is_found_and_one_inside_a_function_is_not() -> None:
    source = """
if True:
    def test_a(): pass
try:
    import tool
except ImportError:
    def test_b(): pass
class TestC:
    with tool:
        def test_c(self):
            def test_d(): pass
"""
    found = suite.functions(ast.parse(source))
    expect_equal(list(found), [("", "test_a"), ("", "test_b"), ("TestC", "test_c")])


@pytest.mark.parametrize(
    ("hidden", "same", "regressed", "expected"),
    [
        (3, 0, 0, rules.ONE_SHOT),
        (2, 1, 0, rules.SAME_DEFECT),
        (2, 1, 1, rules.SAME_DEFECT),
        (2, 0, 1, rules.OTHER_FAILURE),
        (3, 0, 1, rules.UNRELATED),
    ],
)
def test_verdicts(hidden: int, same: int, regressed: int, expected: str) -> None:
    run = {"hidden_pass": hidden, "hidden_total": 3, "regression_fail": regressed}
    run |= {"behavior_fail": 3 - hidden, "same_as_reviewed": same}
    expect_equal(rules.verdict(run), expected)


def test_a_miss_on_names_alone_is_not_graded() -> None:
    run = {"hidden_pass": 1, "hidden_total": 3, "regression_fail": 0, "behavior_fail": 0}
    expect_equal(rules.verdict(run), rules.INTERFACE_ONLY)
    expect_equal(rules.rate_row([rules.INTERFACE_ONLY])["graded"], 0)


@pytest.mark.parametrize("run", [{"error": "x"}, {"timed_out": True}, {}])
def test_a_broken_run_is_never_a_failure_of_the_model(run: Record) -> None:
    expect_equal(rules.verdict(run), rules.NO_RESULT)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("assert 1 == 0\n + where 1", "assert 1 == 0"),
        ("no /t/pytest-of-a/pytest-1/x", "no /other/t/pytest-of-b/pytest-22/x"),
        ("<f at 0x7f01>", "<f at 0x9a02>"),
        ("commit 262689f336 is gone", "commit 93df59029e is gone"),
    ],
)
def test_the_same_failure_has_one_digest(left: str, right: str) -> None:
    expect_equal(rules.failure_digest(left), rules.failure_digest(right))


def test_another_value_is_another_failure() -> None:
    values = {rules.failure_digest(f"assert {value} == 0") for value in (1, 2)}
    expect(len(values) > 1, "two values share a digest")


@pytest.mark.parametrize(
    ("classes", "expected"),
    [
        (["doc-accuracy", "doc-accuracy", "security"], "security"),
        (["logic-error", "edge-case"], "edge-case"),
        (["doc-accuracy"], "doc-accuracy"),
    ],
)
def test_primary_class_prefers_behavior_then_count_then_name(
    classes: list[str], expected: str
) -> None:
    expect_equal(rules.primary_class(classes), expected)


def test_split_cut() -> None:
    first = rules.HELDOUT_FIRST_PR
    expect_equal([rules.split_of(n) for n in (first - 1, first)], ["derive", "heldout"])


def test_a_test_from_an_earlier_fix_is_not_a_test_of_this_fix() -> None:
    kept = "def test_a():\n    assert 1\n"
    before = {PATH: kept + "def test_b():\n    assert 2\n"}
    after = {PATH: "import os\n" + kept + "def test_b():\n    assert 3\ndef test_c():\n    pass\n"}
    keys = [f"tests.test_tool::test_{name}" for name in ("a", "b[1]", "c")]
    expect_equal(rules.changed_tests(keys, after, before), keys[1:])
    expect_equal(rules.changed_tests(keys, after, {}), keys)


BASE = "class Base:\n    def test_a(self):\n        assert {}\n"


def test_an_inherited_test_belongs_to_the_class_that_holds_its_code() -> None:
    child = "class TestB(Base):\n    def test_b(self): pass\nclass TestC(TestB): pass\n"
    keys = [f"tests.test_tool.{name}::test_a" for name in ("TestB", "TestC")]
    after = {PATH: BASE.format(1) + child}
    expect_equal(rules.changed_tests(keys, after, after), [])
    expect_equal(rules.changed_tests(keys, after, {PATH: BASE.format(2) + child}), keys)
    seen = shown(visible=after[PATH])
    expect(
        rules.is_visible(suite.NodeId(PATH, "TestC", "test_a"), seen), "an inherited test is lost"
    )


def test_a_method_of_the_child_wins_over_the_inherited_one() -> None:
    child = "class TestB(Base):\n    def test_a(self):\n        assert 3\n"
    keys = ["tests.test_tool.TestB::test_a"]
    after, before = ({PATH: BASE.format(n) + child} for n in (1, 2))
    expect_equal(rules.changed_tests(keys, after, before), [])


def test_a_test_whose_code_is_in_another_file_is_not_claimed() -> None:
    source = {PATH: "from base import Base\nclass TestB(Base): pass\n"}
    expect_equal(rules.changed_tests(["tests.test_tool.TestB::test_a"], source, {}), [])


def test_a_diamond_follows_the_method_order_of_python() -> None:
    right = "class Right(Base):\n    def test_a(self):\n        assert 3\n"
    diamond = f"class Left(Base): pass\n{right}class TestB(Left, Right): pass\n"
    keys = ["tests.test_tool.TestB::test_a"]
    after, before = ({PATH: BASE.format(n) + diamond} for n in (1, 2))
    expect_equal(rules.changed_tests(keys, after, before), [])
    moved = {PATH: after[PATH].replace("assert 3", "assert 4")}
    expect_equal(rules.changed_tests(keys, moved, after), keys)


@pytest.mark.parametrize(
    ("classes", "claimed"),
    [
        ("class TestB(External, Base): pass\n", False),
        ("class Mid(External): pass\nclass TestB(Mid, Base): pass\n", False),
        ("class TestB(Base, External): pass\n", True),
        ("class Mid: pass\nclass TestB(Mid, Base): pass\n", True),
        ("class Mid(object): pass\nclass TestB(Mid, Base): pass\n", True),
        ("class TestB(Base, Base): pass\n", False),
    ],
)
def test_a_base_from_another_file_can_win_over_the_bases_after_it(
    classes: str, *, claimed: bool
) -> None:
    keys = ["tests.test_tool.TestB::test_a"]
    source = {PATH: BASE.format(1) + classes}
    expect_equal(rules.changed_tests(keys, source, {}), keys if claimed else [])


def test_solution_share_ignores_short_lines() -> None:
    line = "return compute_the_expected_value(argument)"
    held = [rules.solution_share(["x = 1", line], f"a\n{line}\n")]
    held += [rules.solution_share(["x = 1"], "x = 1")]
    expect_equal(held, [1.0, 0.0])


def digests() -> set[str]:
    graders = [({"a": "1"}, {"t": "f"}, ["k"]), ({"a": "2"}, {"t": "f"}, ["k"])]
    graders += [({"a": "1"}, {"t": "g"}, ["k"]), ({"a": "1"}, {"t": "f"}, [])]
    found = set(starmap(rules.grader_digest, graders))
    expect_equal(len(found), len(graders))
    return found


def test_digest_moves_with_every_part_of_the_grader(monkeypatch: pytest.MonkeyPatch) -> None:
    first = digests()
    expect_equal(digests(), first)
    monkeypatch.setattr(rules, "RULES_VERSION", rules.RULES_VERSION + 1)
    expect(first.isdisjoint(digests()), "the rules version is not in the digest")


@pytest.mark.parametrize(("hits", "total", "expected"), [(0, 0, (0.0, 1.0)), (3, 32, (0.03, 0.24))])
def test_wilson_bounds(hits: int, total: int, expected: tuple[float, float]) -> None:
    low, high = rules.wilson(hits, total)
    expect_equal((round(low, 2), round(high, 2)), expected)


def test_rate_leaves_out_runs_that_say_nothing() -> None:
    graded = [rules.ONE_SHOT, rules.SAME_DEFECT, rules.OTHER_FAILURE]
    row = rules.rate_row([*graded, rules.NO_RESULT])
    expect_equal(row["graded"], len(graded))
    expect_equal((row["one_shot"]["hits"], row["same_defect"]["hits"]), (1, 1))
