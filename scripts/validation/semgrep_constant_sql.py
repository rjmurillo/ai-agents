"""Prove that a raw-SQL finding from Semgrep holds constant SQL (issue #7876).

Semgrep's SQLAlchemy raw-query rule matches any ``.execute()`` call whose SQL is
built from parts, including stdlib ``sqlite3`` calls built only from constants.
Excluding the rule would also unblock real injection, because the other SQL rule
in the registry set reports at WARNING. So the gate keeps the rule and clears a
finding only when the source proves that no runtime value reaches the SQL.

A shape the proof does not know keeps the finding blocking. The proof covers one
file, takes the first argument as the SQL, and finds dynamic rebinding by name.
It cannot see SQL that a wrapper takes from a later argument that does not build
the text inline, other code that sets this module's attribute, or reflection
that avoids the listed names.
"""

from __future__ import annotations

import ast
import codecs
import io
import sys
import tokenize
from collections import Counter, defaultdict
from functools import lru_cache, partial
from typing import TYPE_CHECKING, TypeGuard

from scripts.validation.semgrep_findings import findings_are_nonblocking

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.validation.semgrep_findings import JsonValue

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


def report_is_nonblocking(report: dict[str, JsonValue], base_dir: Path) -> bool:
    """Apply the severity policy to a report, and clear constant SQL.

    Returns:
        True if no finding blocks. Relative paths in it resolve from ``base_dir``.
    """
    return findings_are_nonblocking(report, partial(constant_sql_location, base_dir=base_dir))


def constant_sql_location(finding: JsonValue, base_dir: Path) -> str | None:
    """Locate a raw-SQL finding whose ``.execute()`` calls all take constant SQL.

    Returns:
        ``path:line``, or None for another rule and for SQL the file does not prove constant.
    """
    location = None
    match finding:
        case {
            "check_id": rule_id,
            "path": str(path),
            "start": {"line": int(first)},
            "end": {"line": int(last)},
        } if rule_id == RAW_SQL_RULE_ID:
            shown = _printable(path)
            try:
                if _proves_constant((base_dir / path).read_bytes(), first, last):
                    location = f"{shown}:{first}"
            except (
                LookupError,
                MemoryError,
                OSError,
                RecursionError,
                SyntaxError,
                ValueError,
            ) as error:
                reason = _printable(f"{type(error).__name__}: {error}")
                sys.stderr.write(f"NOTE: {shown}: constant-SQL proof failed: {reason}\n")
    return location


def _printable(text: str) -> str:
    return text.encode("unicode_escape").decode()


def _proves_constant(source: bytes, first: int, last: int) -> bool:
    calls, names = _analyze(source)
    # Lines, not columns: a second call on the same line must also be constant.
    at_finding = [
        call for call in calls if call.lineno <= last and (call.end_lineno or call.lineno) >= first
    ]
    return bool(at_finding) and all(_takes_constant_sql(call, names) for call in at_finding)


def _takes_constant_sql(call: ast.Call, names: _ConstantNames) -> bool:
    sql, others = call.args[:1], call.args[1:]
    # A wrapper can take the SQL later, so text that a later argument builds must
    # also be constant. A collection holds bound parameters, unless `**` spreads it.
    spread = [keyword.value if keyword.arg else keyword for keyword in call.keywords]
    built = [
        node
        for argument in (*others, *spread)
        if not isinstance(argument, ast.Tuple | ast.List | ast.Dict)
        for node in ast.walk(argument)
        if _builds_text(node)
    ]
    return bool(sql) and all(map(names.prove, sql + built))


def _builds_text(node: ast.AST) -> TypeGuard[ast.expr]:
    match node:
        case (
            ast.JoinedStr()
            | ast.BinOp(op=ast.Add() | ast.Mod())
            | ast.Call(func=ast.Attribute(attr="format" | "join"))
        ):
            return True
        case _:
            return False


@lru_cache(maxsize=1)
def _analyze(source: bytes) -> tuple[list[ast.Call], _ConstantNames]:
    """Parse one file once for all its findings.

    Returns:
        Its ``.execute()`` calls and the names it binds.

    Raises:
        ValueError: If the finding's line number may not mean the same line here, or
            the file imports a function named ``execute``, which the rule also matches.
    """
    if not _lines_match_semgrep(source):
        message = "the source is not UTF-8 or has a lone carriage return"
        raise ValueError(message)
    tree = ast.parse(source)
    if any(
        isinstance(node, ast.alias) and node.name.split(".")[-1] == "execute"
        for node in ast.walk(tree)
    ):
        message = "the file imports a function named execute"
        raise ValueError(message)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "execute"
    ]
    return calls, _ConstantNames(tree)


def _lines_match_semgrep(source: bytes) -> bool:
    """Check that Python and Semgrep number the lines of ``source`` the same way.

    Returns:
        False for a lone CR, which only Python must treat as a line end, and for
        a declared encoding that can decode other bytes to a line end.
    """
    encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
    return codecs.lookup(encoding).name in {"utf-8", "utf-8-sig"} and (
        b"\r" not in source.replace(b"\r\n", b"\n")
    )


def _parts(node: ast.expr) -> list[ast.expr] | None:
    """List the expressions that decide the value of ``node``.

    A list display is unknown, because a later call can change its items. This
    list of shapes is closed: ADR-054 sets the condition for another one.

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
        case ast.BinOp(left=left, op=ast.Add() | ast.Mod() | ast.Mult(), right=right):
            parts = [left, right]
        case ast.IfExp(body=body, orelse=orelse):
            parts = [body, orelse]
        case ast.Call(func=ast.Attribute(value=template, attr="format" | "join")):
            parts = [template, *node.args, *(keyword.value for keyword in node.keywords)]
    return parts


def _target_names(target: ast.expr) -> list[str]:
    """List the names that take a value, or an item of a value, from an assignment.

    Returns:
        No name for a starred target, because it binds a list.
    """
    names: list[str] = []
    match target:
        case ast.Name(id=name):
            names = [name]
        case ast.Tuple(elts=items) | ast.List(elts=items):
            names = [name for item in items for name in _target_names(item)]
    return names


class _ConstantNames:
    """Decide which expressions in one file can only hold constants.

    A name counts only when every binding of it in the file, in any scope, is an
    assignment of a constant or a loop over one. An item of a constant is also a
    constant. That rejects parameters, shadowing, and rebinding without a model
    of Python scopes.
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
            case ast.MatchClass(kwd_attrs=read):
                self._opaque |= not _DYNAMIC_BINDERS.isdisjoint(read)
            case ast.Constant() | ast.keyword():
                pass
            case _:
                # Assignment targets, parameters, def and class names, `except as`,
                # match captures, and type parameters all bind through a string field.
                bound = [value for _, value in ast.iter_fields(node) if isinstance(value, str)]
                self._opaque |= not _DYNAMIC_BINDERS.isdisjoint(bound)
                self._bindings.update(bound)

    def _keep_assigned_value(self, node: ast.AST) -> None:
        match node:
            case ast.Assign(targets=targets, value=value):
                pass
            case (
                ast.AnnAssign(target=target, value=ast.expr() as value)
                | ast.For(target=target, iter=value)
                | ast.comprehension(target=target, iter=value)
            ):
                targets = [target]
            case _:
                return
        for name in (name for target in targets for name in _target_names(target)):
            self._values[name] += [value]
