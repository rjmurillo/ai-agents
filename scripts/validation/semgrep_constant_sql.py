"""Prove that a raw-SQL finding from Semgrep holds constant SQL (issue #7876).

Semgrep's SQLAlchemy raw-query rule matches any ``.execute()`` call whose SQL is
built from parts, including stdlib ``sqlite3`` calls built only from constants.
Excluding the rule would also unblock real injection, because the other SQL rule
in the registry set reports at WARNING. So the gate keeps the rule and clears a
finding only when the source proves that no runtime value reaches the SQL.

A shape the proof does not know keeps the finding blocking. The proof covers one
file, and it finds dynamic rebinding by name. It cannot see another module or a
mock that sets this module's attribute, a binder reached through a string, or a
write to a closure cell.
"""

from __future__ import annotations

import ast
import io
import tokenize
from collections import Counter, defaultdict
from functools import lru_cache
from typing import TYPE_CHECKING, TypeAlias

if TYPE_CHECKING:
    from pathlib import Path

JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"

RAW_SQL_RULE_ID = (
    "python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query"
)
# Names that can rebind a variable without a binding the syntax tree shows.
_DYNAMIC_BINDERS = frozenset(
    {
        "__builtins__",
        "__dict__",
        "__globals__",
        "__setattr__",
        "eval",
        "exec",
        "f_globals",
        "f_locals",
        "globals",
        "locals",
        "setattr",
        "vars",
    }
)


def is_constant_sql_finding(finding: JsonValue, base_dir: Path) -> bool:
    """Check that every ``.execute()`` call at a raw-SQL finding takes constant SQL.

    Returns:
        True only for the raw-SQL rule, and only when the file proves the SQL constant.
    """
    match finding:
        case {
            "check_id": rule_id,
            "path": str(path),
            "start": {"line": int(first)},
            "end": {"line": int(last)},
        } if rule_id == RAW_SQL_RULE_ID:
            try:
                return _proves_constant((base_dir / path).read_bytes(), first, last)
            except (MemoryError, OSError, RecursionError, SyntaxError, ValueError):
                return False
    return False


def _proves_constant(source: bytes, first: int, last: int) -> bool:
    tree, names = _analyze(source)
    # Lines, not columns: a second call on the same line must also be constant.
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "execute"
        and node.lineno <= last
        and (node.end_lineno or node.lineno) >= first
    ]
    return bool(calls) and all(bool(call.args) and names.prove(call.args[0]) for call in calls)


def _lines_match_semgrep(source: bytes) -> bool:
    """Check that Python and Semgrep number the lines of ``source`` the same way.

    Returns:
        False for a lone CR, which only Python must treat as a line end, and for
        a declared encoding that can decode other bytes to a line end.
    """
    encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
    return encoding.startswith("utf-8") and b"\r" not in source.replace(b"\r\n", b"\n")


@lru_cache(maxsize=1)
def _analyze(source: bytes) -> tuple[ast.Module, _ConstantNames]:
    """Parse one file once for all its findings.

    Returns:
        The syntax tree and the names it binds.

    Raises:
        ValueError: If the finding's line number may not mean the same line here.
    """
    if not _lines_match_semgrep(source):
        raise ValueError  # The caller keeps the finding blocking.
    tree = ast.parse(source)
    return tree, _ConstantNames(tree)


def _parts(node: ast.expr) -> list[ast.expr] | None:
    """List the expressions that decide the value of ``node``.

    Returns:
        An empty list for a literal, or None for a shape the proof does not know.
    """
    parts: list[ast.expr] | None = None
    match node:
        case ast.Constant():
            parts = []
        case ast.JoinedStr(values=values) | ast.Tuple(elts=values):
            parts = values
        case ast.FormattedValue(value=value, format_spec=spec):
            parts = [value, spec] if spec else [value]
        case ast.BinOp(left=left, op=ast.Add() | ast.Mod(), right=right):
            parts = [left, right]
        case ast.Call(func=ast.Attribute(value=template, attr="format")):
            parts = [template, *node.args, *(keyword.value for keyword in node.keywords)]
    return parts


class _ConstantNames:
    """Decide which expressions in one file can only hold constants.

    A name counts only when every binding of it in the file, in any scope, is a
    plain assignment of a constant. That rejects parameters, shadowing, and
    rebinding without a model of Python scopes.
    """

    def __init__(self, tree: ast.Module) -> None:
        self._bindings: Counter[str] = Counter()
        self._values: defaultdict[str, list[ast.expr]] = defaultdict(list)
        self._proved: dict[str, bool] = {}
        self._opaque = False
        for node in ast.walk(tree):
            self._count_bindings(node)
            self._keep_assigned_value(node)

    def prove(self, node: ast.expr) -> bool:
        """Check that ``node`` can only evaluate to a constant.

        Returns:
            False for any shape or name the proof cannot settle.
        """
        if isinstance(node, ast.Name):
            return self._prove_name(node.id)
        parts = _parts(node)
        return parts is not None and all(map(self.prove, parts))

    def _prove_name(self, name: str) -> bool:
        if name in self._proved:
            return self._proved[name]
        self._proved[name] = False  # A name defined through itself stays unproved.
        values = self._values[name]
        self._proved[name] = (
            not self._opaque
            # A class body mangles `__name` to `_Class__name`, so a binding can hide.
            and "__" not in name
            and bool(values)
            and len(values) == self._bindings[name]
            and all(map(self.prove, values))
        )
        return self._proved[name]

    def _count_bindings(self, node: ast.AST) -> None:
        match node:
            case ast.Name(id=used, ctx=ast.Load()) | ast.Attribute(attr=used, ctx=ast.Load()):
                self._opaque |= used in _DYNAMIC_BINDERS
            case ast.alias():
                self._opaque |= node.name == "*" or node.name in _DYNAMIC_BINDERS
                self._bindings[node.asname or node.name.partition(".")[0]] += 1
            case ast.Constant() | ast.keyword():
                pass
            case _:
                # Assignment targets, parameters, def and class names, `except as`,
                # match captures, and type parameters all bind through a string field.
                self._bindings.update(
                    value for _, value in ast.iter_fields(node) if isinstance(value, str)
                )

    def _keep_assigned_value(self, node: ast.AST) -> None:
        match node:
            case ast.Assign(targets=targets, value=value):
                pass
            case ast.AnnAssign(target=target, value=ast.expr() as value):
                targets = [target]
            case _:
                return
        for name in (target.id for target in targets if isinstance(target, ast.Name)):
            self._values[name] += [value]
