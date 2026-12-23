"""Tell, from source alone, whether a module defines a test pytest runs.

The violation ledger uses this to refuse an enforcement module that names a
violation ID but runs no test. It mirrors this repository's pytest settings
and pytest's collection rules with ``ast``; it does not import or run the
module. It checks the module as a whole, so a skipped test that names the ID
still ties when another test in the module runs. Known limits, all left to
review: a skip called at import time, conftest hooks, marks and decorators
such as ``fixture`` imported under another name, test methods inherited
from a base class, the unittest ``runTest`` fallback, bases defined outside
the module, ``__test__`` set from a name, set on a base from outside its
body, switched back on from outside a class body that switched it off, or
looked up through a diamond of bases, a ``pytestmark`` changed by
``insert``, slice assignment, or a conditional value, a ``parametrize``
whose cases are all empty, and an ``xfail`` with a condition, which the
check refuses even when the condition is false.
"""

from __future__ import annotations

import ast
import fnmatch
import re

# pyproject.toml python_functions and python_classes.
TEST_FUNCTION = "test_*"
TEST_CLASS = "Test*"
# pytest does not collect a test class that defines either of these.
CLASS_BLOCKERS = frozenset({"__init__", "__new__"})
UNITTEST_BASES = frozenset({"TestCase", "IsolatedAsyncioTestCase"})
# Marks under which a passing run proves nothing: the test never runs, or a
# failure counts as expected.
NO_PROOF_MARKS = frozenset({"skip", "xfail", "expectedFailure"})


def ties_test(vid: str, source: str) -> bool:
    """Tell whether Python ``source`` defines a test and names ``vid`` in code.

    Args:
        vid: A violation ID such as ``V001``.
        source: Python source text.

    Returns:
        True when the module defines a test pytest collects (a top-level
        ``test_*`` function that is not a fixture, a ``Test*`` class with a
        ``test_*`` method and no ``__init__`` or ``__new__``, or a ``unittest``
        ``TestCase`` subclass with a ``test`` method, none switched off by
        ``__test__`` on the test, here, or on a base in the module, or skipped by
        an unconditional ``skip``, or marked ``xfail`` or ``expectedFailure``)
        and a string literal or an identifier holds the ID, in any case, with
        no letter or digit before it and no digit after it. Comments and
        string statements, docstrings included, do not count, and source that
        does not parse ties nothing.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    mention = re.compile(rf"(?<![a-z0-9]){vid}(?!\d)", re.IGNORECASE)
    named = any(mention.search(text) for text in _code_texts(tree))
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    off = _switched_off(tree.body)
    collected = any(_is_test(node, classes, off) for node in tree.body)
    module_on = _collects(setting=_test_setting(tree.body)) and not _skipped(_marks(tree.body))
    return named and module_on and collected


def _code_texts(tree: ast.Module) -> list[str]:
    # A string that is a whole statement, a docstring or not, is prose.
    prose = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    texts: list[str] = []
    for node in ast.walk(tree):
        match node:
            case ast.Constant(value=str() as text) if id(node) not in prose:
                texts.append(text)
            case ast.Name(id=text) | ast.Attribute(attr=text) | ast.arg(arg=text):
                texts.append(text)
            case (
                ast.FunctionDef(name=text)
                | ast.AsyncFunctionDef(name=text)
                | ast.ClassDef(name=text)
            ):
                texts.append(text)
    return texts


def _is_test(node: ast.stmt, classes: dict[str, ast.ClassDef], off: set[str]) -> bool:
    # ``off`` holds the names the enclosing body switches off with ``__test__``.
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        fixture = any(_last_name(d) == "fixture" for d in node.decorator_list)
        named = fnmatch.fnmatchcase(node.name, TEST_FUNCTION)
        return named and node.name not in off and not fixture and not _skipped(node.decorator_list)
    if (
        not isinstance(node, ast.ClassDef)
        or node.name in off
        or not _collects(setting=_class_setting(node, classes, set()))
    ):
        return False
    if _skipped(_class_marks(node, classes, set())):
        return False
    defs = [m for m in node.body if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef)]
    members_off = _switched_off(node.body)
    # pytest's unittest collector takes any TestCase subclass and its test* methods.
    if _is_unittest(node, classes, set()):
        return any(
            m.name.startswith("test")
            and m.name not in members_off
            and not _skipped(m.decorator_list)
            for m in defs
        )
    return (
        fnmatch.fnmatchcase(node.name, TEST_CLASS)
        and not _has_constructor(node, classes, set())
        and any(_is_test(member, classes, members_off) for member in node.body)
    )


def _has_constructor(node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]) -> bool:
    # pytest finds ``__init__`` and ``__new__`` by attribute lookup, so a local
    # base that defines one blocks the class too.
    own = {m.name for m in node.body if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef)}
    seen = {*seen, node.name}
    local, _ = _local_bases(node, classes, seen)
    return bool(own & CLASS_BLOCKERS) or any(
        _has_constructor(base, classes, seen) for base in local
    )


def _local_bases(
    node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]
) -> tuple[list[ast.ClassDef], list[str]]:
    # Bases defined in this module, then the last names of the other bases.
    names = [_last_name(base) for base in node.bases]
    local = [classes[n] for n in names if n in classes and n not in seen]
    return local, [n for n in names if n not in classes]


def _class_setting(
    node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]
) -> bool | None:
    # ``__test__`` as attribute lookup finds it: the class's own setting, else
    # the first local base, in declaration order, that sets one.
    own = _test_setting(node.body)
    if own is not None:
        return own
    seen = {*seen, node.name}
    local, _ = _local_bases(node, classes, seen)
    settings = (_class_setting(base, classes, seen) for base in local)
    return next((setting for setting in settings if setting is not None), None)


def _is_unittest(node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]) -> bool:
    seen = {*seen, node.name}
    local, outside = _local_bases(node, classes, seen)
    return bool(set(outside) & UNITTEST_BASES) or any(
        _is_unittest(base, classes, seen) for base in local
    )


def _last_name(expr: ast.expr) -> str:
    # The last dotted name, through a call: ``a.b(...)`` gives ``b``.
    target = expr.func if isinstance(expr, ast.Call) else expr
    match target:
        case ast.Attribute(attr=name) | ast.Name(id=name):
            return name
    return ""


def _skipped(marks: list[ast.expr]) -> bool:
    # An unconditional skip or an expected failure. skipif stays a guard.
    return any(_last_name(mark) in NO_PROOF_MARKS for mark in marks)


def _marks(body: list[ast.stmt]) -> list[ast.expr]:
    # The marks the last ``pytestmark`` a module or class body sets holds. A
    # value that reads ``pytestmark``, ``+=``, ``append``, and ``extend`` build
    # on the earlier marks and keep them.
    marks: list[ast.expr] = []
    for stmt in body:
        match stmt:
            case (
                ast.Assign(targets=[ast.Name(id="pytestmark")], value=value)
                | ast.AnnAssign(target=ast.Name(id="pytestmark"), value=value)
            ) if value is not None:
                kept = marks if _reads_pytestmark(value) else []
                marks = [*kept, *_mark_items(value)]
            case ast.AugAssign(target=ast.Name(id="pytestmark"), value=value):
                marks = [*marks, *_mark_items(value)]
            case ast.Expr(
                value=ast.Call(
                    func=ast.Attribute(value=ast.Name(id="pytestmark"), attr="append" | "extend"),
                    args=args,
                )
            ):
                marks = [*marks, *(item for arg in args for item in _mark_items(arg))]
    return marks


def _mark_items(value: ast.expr) -> list[ast.expr]:
    # The marks a ``pytestmark`` value holds: list and tuple items, both sides
    # of a ``+``, or the value itself.
    match value:
        case ast.List(elts=elts) | ast.Tuple(elts=elts):
            return [item for elt in elts for item in _mark_items(elt)]
        case ast.BinOp(left=left, op=ast.Add(), right=right):
            return [*_mark_items(left), *_mark_items(right)]
    return [value]


def _class_marks(
    node: ast.ClassDef, classes: dict[str, ast.ClassDef], seen: set[str]
) -> list[ast.expr]:
    # A class inherits the decorator marks and ``pytestmark`` of its local bases.
    seen = {*seen, node.name}
    local, _ = _local_bases(node, classes, seen)
    inherited = [mark for base in local for mark in _class_marks(base, classes, seen)]
    return [*node.decorator_list, *_marks(node.body), *inherited]


def _reads_pytestmark(value: ast.expr) -> bool:
    return any(isinstance(n, ast.Name) and n.id == "pytestmark" for n in ast.walk(value))


def _switched_off(body: list[ast.stmt]) -> set[str]:
    # Names whose last ``name.__test__ = ...`` in this body stores no plain
    # truthy constant: pytest does not collect them.
    settings: dict[str, bool] = {}
    pairs: list[tuple[ast.expr, ast.expr]]
    for stmt in body:
        match stmt:
            case ast.Assign(targets=targets, value=value):
                pairs = [(t, value) for t in targets]
            case ast.AnnAssign(target=annotated, value=value) if value is not None:
                pairs = [(annotated, value)]
            case _:
                pairs = []
        for lhs, stored in pairs:
            match lhs:
                case ast.Attribute(value=ast.Name(id=name), attr="__test__"):
                    settings[name] = isinstance(stored, ast.Constant) and bool(stored.value)
    return {name for name, on in settings.items() if not on}


def _collects(*, setting: bool | None) -> bool:
    # pytest collects unless ``__test__`` is set off; unset means on.
    return setting is None or setting


def _test_setting(body: list[ast.stmt]) -> bool | None:
    # The last ``__test__`` a module or class body sets: True when it stores a
    # plain truthy constant, False for any other value, None when unset.
    setting: bool | None = None
    for stmt in body:
        match stmt:
            case ast.Assign(targets=targets, value=value) if any(
                isinstance(t, ast.Name) and t.id == "__test__" for t in targets
            ):
                setting = isinstance(value, ast.Constant) and bool(value.value)
            case ast.AnnAssign(target=ast.Name(id="__test__"), value=value) if value is not None:
                setting = isinstance(value, ast.Constant) and bool(value.value)
    return setting
