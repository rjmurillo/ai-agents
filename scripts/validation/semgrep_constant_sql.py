"""Prove that a raw-SQL finding from Semgrep holds constant SQL (issue #7876).

Semgrep's SQLAlchemy raw-query rule matches any ``.execute()`` call whose SQL is
built from parts, including stdlib ``sqlite3`` calls built only from constants.
Excluding the rule would also unblock real injection, because the other SQL rule
in the registry set reports at WARNING. So the gate keeps the rule and clears a
finding only when the source proves that no runtime value reaches the SQL.

A shape the proof does not know keeps the finding blocking. The proof covers one
file, and it finds dynamic rebinding by name. It cannot see another module or a
mock that sets this module's attribute, or a binder reached through a string.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from pathlib import Path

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


def is_constant_sql_finding(finding: object, base_dir: Path) -> bool:
    """Return True when every ``.execute()`` call at the finding takes constant SQL."""
    if not isinstance(finding, dict) or finding.get("check_id") != RAW_SQL_RULE_ID:
        return False
    path = finding.get("path")
    first, last = _line(finding.get("start")), _line(finding.get("end"))
    if not isinstance(path, str) or first is None or last is None:
        return False
    try:
        source = (base_dir / path).read_bytes()
        if b"\r" in source.replace(b"\r\n", b"\n"):
            return False  # Python ends a line at a lone CR; Semgrep may not.
        tree = ast.parse(source)
        calls = _execute_calls(tree, first, last)
        constants = _ConstantNames(tree)
        return bool(calls) and all(
            bool(call.args) and constants.prove(call.args[0]) for call in calls
        )
    except (MemoryError, OSError, RecursionError, SyntaxError, ValueError):
        return False


def _line(position: object) -> int | None:
    line = position.get("line") if isinstance(position, dict) else None
    return line if isinstance(line, int) else None


def _execute_calls(tree: ast.Module, first: int, last: int) -> list[ast.Call]:
    """Return each ``.execute()`` call that shares a line with the finding.

    Lines, not columns: a second call on the same line must also be constant.
    """
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "execute"
        and node.lineno <= last
        and (node.end_lineno or node.lineno) >= first
    ]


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
            self._record(node)

    def prove(self, node: ast.expr) -> bool:
        """Return True when ``node`` can only evaluate to a constant."""
        match node:
            case ast.Constant():
                return True
            case ast.Name():
                return self._prove_name(node.id)
            case ast.JoinedStr(values=parts) | ast.Tuple(elts=parts):
                return all(map(self.prove, parts))
            case ast.FormattedValue(value=value, format_spec=spec):
                return self.prove(value) and (spec is None or self.prove(spec))
            case ast.BinOp(left=left, op=ast.Add() | ast.Mod(), right=right):
                return self.prove(left) and self.prove(right)
            case ast.Call(func=ast.Attribute(value=template, attr="format")):
                arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
                return self.prove(template) and all(map(self.prove, arguments))
        return False

    def _prove_name(self, name: str) -> bool:
        # A class body mangles `__name` to `_Class__name`, so a binding can hide.
        if self._opaque or "__" in name:
            return False
        if name not in self._proved:
            self._proved[name] = False  # A name defined through itself stays unproved.
            values = self._values[name]
            self._proved[name] = (
                bool(values)
                and len(values) == self._bindings[name]
                and all(map(self.prove, values))
            )
        return self._proved[name]

    def _record(self, node: ast.AST) -> None:
        match node:
            case ast.Name(id=used, ctx=ast.Load()) | ast.Attribute(attr=used, ctx=ast.Load()):
                self._opaque = self._opaque or used in _DYNAMIC_BINDERS
            case ast.alias():
                self._opaque = self._opaque or node.name == "*" or node.name in _DYNAMIC_BINDERS
                self._bindings[node.asname or node.name.partition(".")[0]] += 1
            case ast.Constant() | ast.keyword():
                pass
            case _:
                # Parameters, def and class names, `except as`, match captures,
                # and type parameters all bind through a string field.
                self._bindings.update(
                    value for _, value in ast.iter_fields(node) if isinstance(value, str)
                )
        if isinstance(node, ast.Assign):
            targets, assigned = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, assigned = [node.target], node.value
        else:
            return
        for target in targets:
            if isinstance(target, ast.Name):
                self._values[target.id].append(assigned)
