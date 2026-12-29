"""Find the code of its own file that a test uses (issue #8614).

A run says nothing about a test that the base skips or fails. So there, a new constant,
fixture, or class decorator counts as much as a new assertion.
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

#: These act on a test that does not name them.
UNNAMED = frozenset({"pytestmark", "autouse", "*"})


def words(*nodes: ast.AST) -> Iterator[str]:
    """Yield each name that the code uses. The name of a fixture can stand in a text."""
    for part in (part for node in nodes for part in ast.walk(node)):
        match part:
            case ast.Name(id=word) | ast.arg(arg=word) | ast.Constant(value=str(word)):
                yield word
            case ast.keyword(arg=str(word)):
                yield word
            case ast.alias(name=name, asname=other):
                yield other or name.partition(".")[0]


def gives(item: ast.stmt) -> set[str]:
    """
    Returns:
        The names under which other code can use a statement of the module.
    """
    match item:
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            # A fixture can have another name than its function.
            calls = [call for call in item.decorator_list if isinstance(call, ast.Call)]
            return {item.name, *words(*(part for call in calls for part in call.keywords))}
        case ast.ClassDef():
            return {item.name}
    inner = {str(getattr(part, "name", "")) for part in ast.walk(item)}
    return inner.union(words(item))


def is_test_code(item: ast.stmt) -> bool:
    """
    Returns:
        Whether the statement is a test function.
    """
    match item:
        case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
            return name.startswith("test")
    return False


def tests_of(
    body: Iterable[ast.stmt], groups: Mapping[str, ast.stmt]
) -> Iterator[tuple[str, list[ast.stmt]]]:
    """Yield the name and the code of each test, with its classes but not their other tests."""
    for item in body:
        if isinstance(item, ast.ClassDef):
            rest = [part for part in item.body if not is_test_code(part)]
            own = ast.ClassDef(item.name, item.bases, item.keywords, rest, item.decorator_list)
            yield from tests_of(item.body, {**groups, item.name: own})
        elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_test_code(item):
            yield "::".join([*groups, item.name]), [*groups.values(), item]


def test_code(source: str) -> dict[str, list[str]]:
    """
    Returns:
        For each test, its code and the code of the file that it uses, with no comments and no
        layout. Nothing when the text does not parse.
    """
    try:
        body = ast.parse(source).body
    except SyntaxError:
        return {}
    others = {item: gives(item) for item in body if not is_test_code(item)}
    found: dict[str, list[str]] = {}
    for name, own in tests_of(body, {}):
        used: set[ast.stmt] = set()
        more, known = set(own), set(UNNAMED)
        while more:
            used |= more
            known.update(words(*more))
            more = {item for item, names in others.items() if names & known} - used
        code = own + [item for item in others if item in used]
        found[name] = found.get(name, []) + [ast.dump(item) for item in code]
    return found
