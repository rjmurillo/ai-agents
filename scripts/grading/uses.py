"""Find the code of its own file that can act on a test (issue #8614).

A run says nothing about a test that the base skips or fails. So there, a new constant,
fixture, or class decorator counts as much as a new assertion. Only code that the test cannot
reach by a name is left out, and code that acts without a name always counts.
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator

#: pytest, unittest, or Python calls or reads these without a use in the test.
UNNAMED = ("autouse", "pytestmark", "pytest_", "setup", "teardown", "setUp", "tearDown", "__", "*")


def words(*nodes: ast.AST) -> Iterator[str]:
    """Read the names in some code. The name of a fixture can stand in a text.

    Yields:
        Each name that the code uses.
    """
    for part in (part for node in nodes for part in ast.walk(node)):
        match part:
            case ast.Name(id=word) | ast.arg(arg=word) | ast.Attribute(attr=word):
                yield word
            case ast.keyword(arg=str(word)) | ast.Constant(value=str(word)):
                yield word


def names_of(item: ast.stmt) -> set[str] | None:
    """
    Returns:
        The names by which other code reaches a statement, or None when it needs no name.
    """
    names: set[str] = set()
    match item:
        case ast.Expr(value=ast.Constant()):
            return names
        case ast.Import(names=parts) | ast.ImportFrom(names=parts):
            names = {part.asname or part.name.partition(".")[0] for part in parts}
        case ast.Assign(targets=[ast.Name(id=name)]) | ast.AnnAssign(target=ast.Name(id=name)):
            names = {name}
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            # A fixture can have another name than its function.
            calls = [call for call in item.decorator_list if isinstance(call, ast.Call)]
            names = {item.name, *words(*(part for call in calls for part in call.keywords))}
        case ast.ClassDef(name=name):
            names = {name}
        case ast.If(body=body, orelse=other):
            for inner in map(names_of, body + other):
                if inner is None:
                    return None
                names |= inner
        case _:
            return None
    return None if any(name.startswith(UNNAMED) for name in names) else names


def items_of(
    body: Iterable[ast.stmt], own: Collection[str], *, inside: bool
) -> Iterator[tuple[ast.stmt, set[str] | None]]:
    """Take a module apart. The class of the test comes in parts.

    Yields:
        Each statement with its names.
    """
    for item in body:
        if isinstance(item, ast.ClassDef) and item.name in own:
            yield ast.ClassDef(item.name, item.bases, item.keywords, [], item.decorator_list), None
            yield from items_of(item.body, own, inside=True)
            continue
        test = str(getattr(item, "name", "")).startswith("test")
        # In its class, only the other tests are out of reach.
        yield item, None if inside and not test else names_of(item)


def code_of(source: str, test: str) -> list[str] | None:
    """
    Returns:
        The code that can act on a test, with no comments and no layout, or None when the text
        does not parse. The test has its name as in pytest, with its classes.
    """
    own = test.split("::")
    try:
        items = list(items_of(ast.parse(source).body, own, inside=False))
    except SyntaxError:
        return None
    known, size = set(own), 0
    while size != len(known):
        size = len(known)
        used = [item for item, names in items if names is None or names & known]
        known.update(words(*used))
    return [ast.dump(item) for item in used]
