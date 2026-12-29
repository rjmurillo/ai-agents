"""Find the code in a file that can act on a test (issue #8614).

A run says nothing about a test that the base skips or fails. So there, a new constant,
fixture, or class decorator counts as much as a new assertion. Only code that the test cannot
reach by a name is left out, and code that acts without a name always counts.

Limits: an effect that somebody hides on purpose, for example in a default argument, is not
seen. Who does that can also forge a result, a risk that ADR-101 accepts. A fixture that only
a fixture of a ``conftest.py`` uses is not seen either, and neither is a change of an imported
object by a constant.
"""

from __future__ import annotations

import ast
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator

#: pytest or unittest calls or reads these without a use in the test.
UNNAMED = re.compile(
    r"pytestmark|pytest_\w+|(setup|teardown)_(module|function)|(setUp|tearDown)Module"
    r"|__test__|\*"
)


def words(*nodes: ast.AST | None) -> Iterator[str]:
    """Read the names in some code. The name of a fixture can stand in a text.

    Yields:
        Each name that the code uses.
    """
    for part in (part for node in nodes if node for part in ast.walk(node)):
        match part:
            case ast.Name(id=word) | ast.arg(arg=word) | ast.Attribute(attr=word):
                yield word
            case ast.keyword(arg=str(word)) | ast.Constant(value=str(word)) | ast.alias(name=word):
                yield word


def fixture_names(item: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """
    Returns:
        The names that a decorator gives to a fixture. One for each test counts as a hook.
    """
    names: set[str] = set()
    for call in item.decorator_list:
        if isinstance(call, ast.Call) and "fixture" in words(call.func):
            for option in call.keywords:
                names.update(words(option.value) if option.arg == "name" else ())
                names.update({"pytestmark"} if option.arg == "autouse" else ())
    return names


def names_of(item: ast.stmt, made: Collection[str]) -> set[str] | None:
    """
    Returns:
        The names by which other code reaches a statement, or None when it needs no name. A
        statement that calls a method of a constant made in the file can change that constant.
    """
    names: set[str] = set()
    match item:
        case ast.Expr(value=ast.Constant()):
            pass
        case ast.Import(names=parts) | ast.ImportFrom(names=parts):
            names = {part.asname or part.name.partition(".")[0] for part in parts}
        case (
            ast.Assign(targets=[ast.Name(id=name)], value=value)
            | ast.AnnAssign(target=ast.Name(id=name), value=value)
        ):
            if "importorskip" in words(value):
                return None
            calls = [part.func for part in ast.walk(item) if isinstance(part, ast.Call)]
            objects = [call.value for call in calls if isinstance(call, ast.Attribute)]
            names = {name, *(set(words(*objects)) & set(made))}
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            names = {item.name, *fixture_names(item)}
        case ast.ClassDef(name=name):
            names = {name}
        case _:
            return None
    return None if any(map(UNNAMED.fullmatch, names)) else names


def items_of(
    body: Iterable[ast.stmt], own: Collection[str], made: Collection[str]
) -> Iterator[tuple[ast.stmt, set[str] | None]]:
    """Take a module apart: imports by name, an ``if`` by statement, the own class by test.

    Yields:
        Each statement with its names.
    """
    for item in body:
        match item:
            case ast.ClassDef(name=name, bases=bases, keywords=options) if name in own:
                apart = [
                    part
                    for part in item.body
                    if (name := str(getattr(part, "name", ""))).startswith("test") or name in own
                ]
                rest = [part for part in item.body if part not in apart]
                yield ast.ClassDef(item.name, bases, options, rest, item.decorator_list), None
                yield from items_of(apart, own, made)
            case ast.If(test=ast.Name() | ast.Attribute(), body=yes, orelse=no):
                for inner, names in items_of(yes, own, made):
                    yield ast.If(item.test, [inner], []), names
                for inner, names in items_of(no, own, made):
                    yield ast.If(item.test, [], [inner]), names
            case ast.Import() | ast.ImportFrom():
                for part in item.names:
                    single = (
                        ast.Import([part])
                        if isinstance(item, ast.Import)
                        else ast.ImportFrom(item.module, [part], item.level)
                    )
                    yield single, names_of(single, made)
            case _:
                yield item, names_of(item, made)


def made_in(body: Collection[ast.stmt]) -> set[str]:
    """
    Returns:
        The names that a module gives to its own objects and classes.
    """
    classes = {item.name for item in body if isinstance(item, ast.ClassDef)}
    plain = [item for item in body if not isinstance(item, ast.FunctionDef | ast.ClassDef)]
    parts = [part for item in plain for part in ast.walk(item) if isinstance(part, ast.Name)]
    return classes | {part.id for part in parts if isinstance(part.ctx, ast.Store)}


def reach(source: str, names: Collection[str]) -> tuple[list[str], set[str]]:
    """
    Returns:
        The code that can act on something that uses the names, with no comments and no layout,
        and all names that this code uses. A text that does not parse is one piece of code.
    """
    known, size = set(names), 0
    try:
        body = ast.parse(source.removeprefix("\ufeff")).body
    except SyntaxError:
        return [source], known
    items = list(items_of(body, names, made_in(body)))
    while size != len(known):
        size = len(known)
        used = [item for item, by in items if by is None or by & known]
        known.update(words(*used))
    return [ast.dump(item) for item in used], known


def code_of(source: str, test: str) -> list[str]:
    """
    Returns:
        The code that can act on a test of the file. The test has its name as in pytest, with
        its classes.
    """
    return reach(source, test.split("::"))[0]


def taken(source: str, test: str, module: str) -> set[str] | None:
    """Find what a test takes from another module. It can also be a test of a shared class.

    Returns:
        The names in that module, or None when the file of the test does not import it. Then the
        test can reach it only through a third file.
    """
    own = test.split("::")
    known = reach(source, own)[1]
    tree = ast.walk(ast.parse(source.removeprefix("\ufeff")))
    imports = [item for item in tree if isinstance(item, ast.Import | ast.ImportFrom)]
    parts = [part for item in imports for part in item.names]
    inside = [
        part.name
        for item in imports
        if isinstance(item, ast.ImportFrom) and _last(item.module) == module
        for part in item.names
    ]
    names = {*own, *inside} & known
    if "*" in inside or any(_last(part.name) == module for part in parts):
        # What another import brings in does not come from this module.
        return names | known - {part.asname or part.name for part in parts}
    return names if inside else None


def _last(name: str | None) -> str:
    return (name or "").rpartition(".")[2]
