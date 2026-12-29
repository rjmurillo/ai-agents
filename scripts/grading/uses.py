"""Find the code of its own file that can act on a test (issue #8614).

A run says nothing about a test that the base skips or fails. So there, a new constant,
fixture, or class decorator counts as much as a new assertion. Only code that the test cannot
reach by a name is left out, and code that acts without a name always counts.

Limits: an effect that somebody hides on purpose, for example in a default argument, is not
seen. Who does that can also forge a result, a risk that ADR-101 accepts. A fixture that only
a fixture of a ``conftest.py`` uses is not seen either.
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
            case ast.keyword(arg=str(word)) | ast.Constant(value=str(word)):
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


def names_of(item: ast.stmt) -> set[str] | None:
    """
    Returns:
        The names by which other code reaches a statement, or None when it needs no name.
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
            # The call of a method can change its object.
            calls = [part.func for part in ast.walk(item) if isinstance(part, ast.Call)]
            names = {
                name,
                *words(*(call.value for call in calls if isinstance(call, ast.Attribute))),
            }
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            names = {item.name, *fixture_names(item)}
        case ast.ClassDef(name=name):
            names = {name}
        case ast.If(test=ast.Name() | ast.Attribute(), body=body, orelse=other):
            for inner in map(names_of, body + other):
                if inner is None:
                    return None
                names |= inner
        case _:
            return None
    return None if any(map(UNNAMED.fullmatch, names)) else names


def items_of(
    body: Iterable[ast.stmt], own: Collection[str]
) -> Iterator[tuple[ast.stmt, set[str] | None]]:
    """Take a module apart: each name of an import, and each test in the class of the test.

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
                yield from items_of(apart, own)
            case ast.Import() | ast.ImportFrom():
                for part in item.names:
                    single = (
                        ast.Import([part])
                        if isinstance(item, ast.Import)
                        else ast.ImportFrom(item.module, [part], item.level)
                    )
                    yield single, names_of(single)
            case _:
                yield item, names_of(item)


def code_of(source: str, test: str) -> list[str] | None:
    """
    Returns:
        The code that can act on a test, with no comments and no layout, or None when the text
        does not parse. The test has its name as in pytest, with its classes.
    """
    own = test.split("::")
    try:
        items = list(items_of(ast.parse(source.removeprefix("\ufeff")).body, own))
    except SyntaxError:
        return None
    known, size = set(own), 0
    while size != len(known):
        size = len(known)
        used = [item for item, names in items if names is None or names & known]
        known.update(words(*used))
    return [ast.dump(item) for item in used]
