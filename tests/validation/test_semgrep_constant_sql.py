"""The pre-push gate clears a raw-SQL finding only for proved constant SQL (issue #7876)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.validation.semgrep_constant_sql import (
    RAW_SQL_RULE_ID,
    constant_sql_location,
    report_is_nonblocking,
)

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.validation.semgrep_findings import JsonValue

HEADER = 'import sqlite3\nTABLE = "rows"\nCOLUMNS = "a, b"\n'


def _finding(target: Path, first: int, last: int, **changes: JsonValue) -> dict[str, JsonValue]:
    return {
        "check_id": RAW_SQL_RULE_ID,
        "path": str(target),
        "start": {"line": first},
        "end": {"line": last},
        "extra": {"severity": "ERROR"},
        **changes,
    }


def _proved(finding: dict[str, JsonValue], base_dir: Path) -> bool:
    return constant_sql_location(finding, base_dir) is not None


def _expect(*, actual: JsonValue, expected: JsonValue) -> None:
    if actual != expected:
        pytest.fail(f"Expected {expected!r}, got {actual!r}")


def _clears(tmp_path: Path, body: str, header: str = HEADER) -> bool:
    # The finding spans the whole of `body`.
    target = tmp_path / "source.py"
    target.write_text(header + body, encoding="utf-8", newline="\n")
    first = header.count("\n") + 1
    finding = _finding(target, first, first + body.count("\n"))
    return _proved(finding, tmp_path)


@pytest.mark.parametrize(
    "body",
    [
        'c.execute(f"SELECT {COLUMNS} FROM {TABLE}")',
        'c.execute(f"SELECT {COLUMNS!s:>{10}} FROM rows")',
        'c.execute("SELECT a FROM " + TABLE)',
        'c.execute("SELECT %s FROM %s" % (COLUMNS, TABLE))',
        'c.execute("SELECT {} FROM {t}".format(COLUMNS, t=TABLE))',
        'c.execute(f"SELECT a FROM {TABLE} WHERE a = ?", (value,))',
        'c.execute(f"SELECT a FROM {TABLE} WHERE a LIKE ?", (f"%{value}%",))',
        'c.execute(f"SELECT a FROM {TABLE} WHERE a = ?", values)',
        'c.execute(f"SELECT a FROM {TABLE} WHERE a = ?", tuple(values))',
        'c.execute(f"SELECT a FROM {TABLE}", values if values else ())',
        'c.execute(f"SELECT a FROM {TABLE} WHERE a = :a", params={"a": f"%{value}%"})',
        'dict(\n    c.execute(\n        f"SELECT a FROM {TABLE}"\n    )\n)',
        'QUERY: str = f"SELECT a FROM {TABLE}"\nc.execute(QUERY)',
        'for name in ("a", TABLE):\n    c.execute(f"DELETE FROM {name}")',
        'for name, column in (("a", "b"), (TABLE, "c")):\n    c.execute(f"{column} {name}")',
        '[c.execute(f"DELETE FROM {name}") for name in ("a", TABLE)]',
        'left, [right] = "a", (TABLE,)\nc.execute(f"SELECT {left} FROM {right}")',
        'c.execute(f"DELETE FROM {TABLE if new else COLUMNS}")',
        'names = ("a", TABLE)\nc.execute("SELECT " + ", ".join(names))',
        'c.execute("VALUES " + "(?), " * 3)',
        (
            "def f(c):\n    q = 'SELECT ' + TABLE\n    c.execute(q)\n"
            "def g(c):\n    q = 'DELETE ' + TABLE\n    c.execute(q)"
        ),
    ],
)
def test_constant_sql_clears(tmp_path: Path, body: str) -> None:
    _expect(actual=_clears(tmp_path, body), expected=True)


@pytest.mark.parametrize(
    "body",
    [
        'c.execute(f"SELECT a FROM {name}")',
        'c.execute("SELECT a FROM rows WHERE a = " + name)',
        'c.execute("SELECT a FROM rows WHERE a = %s" % name)',
        'c.execute("SELECT a FROM {}".format(name))',
        'c.execute("SELECT a FROM {}".format(*names))',
        'c.execute("SELECT a FROM {t}".format(**names))',
        'c.execute(name.format("rows"))',
        'c.execute(f"SELECT a FROM {TABLE:{name}}")',
        'c.execute(f"SELECT a FROM {input()}")',
        'c.execute(f"SELECT a FROM {config.TABLE}")',
        'c.execute(f"SELECT a FROM {TABLE}"); c.execute(f"SELECT a FROM {name}")',
        'for name in names:\n    c.execute(f"DELETE FROM {name}")',
        'for name in ("a", runtime):\n    c.execute(f"DELETE FROM {name}")',
        'first, *rest = "a", "b"\nrest.append(name)\nc.execute(f"SELECT {rest}")',
        'items = ["a"]\nitems.append(name)\nc.execute("SELECT " + ", ".join(items))',
        'c.execute(f"DELETE FROM {TABLE if new else name}")',
        'c.execute(f"DELETE FROM {name or TABLE}")',
        'c.execute(", ".join(names))',
        'c.execute("SELECT 1" - TABLE)',
        "c.execute(*names)",
        "c.execute()",
        'c.execute(f"shard-{TABLE}", f"DELETE FROM {name}")',
        'c.execute("shard-" + TABLE, "DELETE FROM " + name)',
        'c.execute(f"shard-{TABLE}", sql="DELETE FROM {}".format(name))',
        'c.execute(f"shard-{TABLE}", text(f"DELETE FROM {name}"))',
        'c.execute(f"shard-{TABLE}", f"DELETE FROM {name}".strip())',
        'c.execute(f"shard-{TABLE}", name or "DELETE FROM " + name)',
        'c.execute(f"shard-{TABLE}", (sql := "DELETE FROM %s" % name))',
        'c.execute(f"shard-{TABLE}", *[f"DELETE FROM {name}"])',
        'c.execute(f"shard-{TABLE}", **{"sql": f"DELETE FROM {name}"})',
        'from db import execute\nexecute(f"DELETE FROM {name}"); c.execute("SELECT 1")',
        'from db import execute as run\nrun(f"DELETE FROM {name}"); c.execute("SELECT 1")',
        'import db.execute as run\nrun(f"DELETE FROM {name}"); c.execute("SELECT 1")',
        "print(TABLE)",
    ],
)
def test_runtime_sql_keeps_blocking(tmp_path: Path, body: str) -> None:
    _expect(actual=_clears(tmp_path, body), expected=False)


@pytest.mark.parametrize(
    "binding",
    [
        "def f(TABLE): pass",
        "def f(*TABLE): pass",
        "f = lambda TABLE: TABLE",
        "def f(v):\n    global TABLE\n    TABLE = v",
        "TABLE += name",
        "(TABLE, other) = names",
        "for TABLE in names: pass",
        "[0 for TABLE in names]",
        "with name as TABLE: pass",
        "(TABLE := name)",
        "import TABLE",
        "import TABLE.child",
        "from names import other as TABLE",
        "from names import *",
        "def TABLE(): pass",
        "class TABLE: pass",
        "try: pass\nexcept OSError as TABLE: pass",
        "match name:\n    case [*TABLE]: pass",
        "match name:\n    case {**TABLE}: pass",
        "match name:\n    case str() as TABLE: pass",
        "def f[TABLE](): pass",
        "del TABLE",
        "module.TABLE = name",
        "globals()['TABLE'] = name",
        "locals()['TABLE'] = name",
        "locals().update(names)",
        "f.__globals__['TABLE'] = name",
        "sys._getframe().f_globals['TABLE'] = name",
        "module.__setattr__('TABLE', name)",
        "from builtins import setattr as bind\nbind(module, 'TABLE', name)",
        "def f(c, TABLE='rows'): pass",
        "exec(name)",
        "eval(name)",
        "vars()['TABLE'] = name",
        "sys._getframe().f_locals['TABLE'] = name",
        "__builtins__['TABLE'] = name",
        "setattr(module, 'TABLE', name)",
        "module.__dict__['TABLE'] = name",
        "try: f.__globals__ |= {'TABLE': name}\nexcept AttributeError: pass",
        "match module:\n    case object(__dict__=space): space['TABLE'] = name",
    ],
)
def test_any_other_binding_of_the_name_keeps_blocking(tmp_path: Path, binding: str) -> None:
    _expect(
        actual=_clears(tmp_path, 'c.execute(f"SELECT {TABLE}")', header=f"{HEADER}{binding}\n"),
        expected=False,
    )


@pytest.mark.parametrize(
    "header",
    [
        "TABLE = OTHER\nOTHER = TABLE\n",
        "TABLE = TABLE + 'x'\n",
        "",
        "__TABLE = 'a'\nTABLE = __TABLE\n",
        (
            "_A__T = 'a'\nTABLE = _A__T\n"
            "class A:\n    def f(self, v):\n        global __T\n        __T = v\n"
        ),
    ],
)
def test_unresolvable_names_keep_blocking(tmp_path: Path, header: str) -> None:
    _expect(actual=_clears(tmp_path, 'c.execute(f"SELECT {TABLE}")', header=header), expected=False)


@pytest.mark.parametrize(
    "changes",
    [
        {"check_id": "python.lang.security.audit.formatted-sql-query.formatted-sql-query"},
        {"path": "missing.py"},
        {"path": None},
        {"start": None},
        {"end": {"line": "4"}},
    ],
)
def test_other_rules_and_malformed_findings_keep_blocking(
    tmp_path: Path, changes: dict[str, JsonValue]
) -> None:
    target = tmp_path / "source.py"
    target.write_text(f'{HEADER}c.execute(f"SELECT {{TABLE}}")\n', encoding="utf-8")
    _expect(actual=_proved(_finding(target, 4, 4), tmp_path), expected=True)
    _expect(actual=_proved(_finding(target, 4, 4, **changes), tmp_path), expected=False)


@pytest.mark.parametrize(
    "source",
    [
        b"def broken(:\n",
        b"\xff\xfe\n",
        b"x = 1\0\n",
        b"-" * 100_000 + b"1\n",
        b"c.execute(" + b"a+" * 5_000 + b"a)\n",
    ],
)
def test_unparseable_source_keeps_blocking(
    tmp_path: Path, source: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "source.py"
    target.write_bytes(source)
    _expect(actual=_proved(_finding(target, 1, 1), tmp_path), expected=False)
    _expect(actual="constant-SQL proof failed" in capsys.readouterr().err, expected=True)


@pytest.mark.parametrize(
    ("encoding", "cleared"),
    [("utf-8", True), ("utf8", True), ("latin-1", False), ("utf-7", False), ("unknown", False)],
)
def test_only_utf8_source_clears(tmp_path: Path, encoding: str, *, cleared: bool) -> None:
    target = tmp_path / "source.py"
    target.write_bytes(f"# coding: {encoding}\nT = 'a'\nc.execute(f'{{T}}')\n".encode())
    _expect(actual=_proved(_finding(target, 3, 3), tmp_path), expected=cleared)


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("from db import execute\n", "ValueError: the file imports a function named execute"),
        ("x = 1\ry = 2\n", "ValueError: the source is not UTF-8 or has a lone carriage return"),
    ],
)
def test_refused_file_names_the_reason(
    tmp_path: Path, source: str, reason: str, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "source.py"
    target.write_bytes(source.encode())
    _expect(actual=_proved(_finding(target, 1, 1), tmp_path), expected=False)
    _expect(actual=reason in capsys.readouterr().err, expected=True)


def test_printed_path_escapes_control_characters(tmp_path: Path) -> None:
    target = tmp_path / "a\u202e\x9b\n\x1b.py"
    target.write_text('c.execute("a" + "b")\n', encoding="utf-8")
    location = constant_sql_location(_finding(target, 1, 1), tmp_path)
    _expect(actual=str(location).endswith("a\\u202e\\x9b\\n\\x1b.py:1"), expected=True)


def test_location_is_the_first_line_of_a_relative_path(tmp_path: Path) -> None:
    body = 'c.execute(\n    "a"\n    + "b"\n)\n'
    (tmp_path / "source.py").write_text(body, encoding="utf-8")
    finding = _finding(tmp_path, 2, 3, path="source.py")
    _expect(actual=constant_sql_location(finding, tmp_path), expected="source.py:2")


@pytest.mark.parametrize(
    ("lines", "nonblocking", "notes"), [((1,), True, 1), ((2,), False, 0), ((1, 2), False, 0)]
)
def test_report_passes_only_when_every_finding_is_cleared(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    lines: tuple[int, ...],
    *,
    nonblocking: bool,
    notes: int,
) -> None:
    body = 'c.execute("a" + "b")\nc.execute("a" + name)\n'
    (tmp_path / "source.py").write_text(body, encoding="utf-8")
    advisory = _finding(tmp_path, 2, 2, path="source.py", extra={"severity": "WARNING"})
    blocking = [_finding(tmp_path, line, line, path="source.py") for line in lines]
    report: dict[str, JsonValue] = {"results": [advisory, *blocking]}
    _expect(actual=report_is_nonblocking(report, tmp_path), expected=nonblocking)
    _expect(actual=capsys.readouterr().err.count("cleared, the file proves"), expected=notes)


def test_encoded_newline_cannot_hide_a_runtime_call(tmp_path: Path) -> None:
    """UTF-7 decodes ``+AAo-`` to a newline, which moves a decoy to the finding's line."""
    target = tmp_path / "source.py"
    target.write_bytes(b"# coding: utf-7\n# +AAo-c.execute('a')\nc.execute(f'{name}')\n")
    _expect(actual=_proved(_finding(target, 3, 3), tmp_path), expected=False)


def test_lone_carriage_return_keeps_blocking(tmp_path: Path) -> None:
    """Python counts a lone CR as a line end, so a decoy call could take the finding's line."""
    target = tmp_path / "source.py"
    target.write_bytes(b"#\rc.execute('a')\nc.execute(f'{name}')\n")
    _expect(actual=_proved(_finding(target, 2, 2), tmp_path), expected=False)
    target.write_bytes(b"T = 'a'\r\nc.execute(f'{T}')\r\n")
    _expect(actual=_proved(_finding(target, 2, 2), tmp_path), expected=True)
