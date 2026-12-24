"""Prove that a raw-SQL finding from Semgrep holds constant SQL (issue #7876).

Semgrep's SQLAlchemy raw-query rule matches any ``.execute()`` call whose SQL is
built from parts, including stdlib ``sqlite3`` calls built only from constants.
Excluding the rule would also unblock real injection, because the other SQL rule
in the registry set reports at WARNING. So the gate keeps the rule and clears a
finding only when the source proves that no runtime value reaches the SQL.

Every doubt keeps the finding blocking. The proof covers one file: it cannot see
another module that assigns to this module's attribute at run time.
"""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
from pathlib import Path

RAW_SQL_RULE_ID = (
    "python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query"
)
# Names that can rebind a variable without a binding the syntax tree shows.
_DYNAMIC_BINDERS = frozenset({"__dict__", "eval", "exec", "globals", "setattr", "vars"})


def is_constant_sql_finding(finding: object, base_dir: Path) -> bool:
    """Return True when every ``.execute()`` call at the finding takes constant SQL."""
    if not isinstance(finding, dict) or finding.get("check_id") != RAW_SQL_RULE_ID:
        return False
    path = finding.get("path")
    first, last = _line(finding.get("start")), _line(finding.get("end"))
    if not isinstance(path, str) or first is None or last is None:
        return False
    try:
        tree = ast.parse((base_dir / path).read_bytes())
        calls = _execute_calls(tree, first, last)
        constants = _ConstantNames(tree)
        return bool(calls) and all(
            bool(call.args) and constants.prove(call.args[0]) for call in calls
        )
    except (OSError, RecursionError, SyntaxError, ValueError):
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
        # A class body mangles a `__name`, so its binding can hide.
        if self._opaque or name.startswith("__"):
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
                self._opaque = self._opaque or node.name == "*"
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
