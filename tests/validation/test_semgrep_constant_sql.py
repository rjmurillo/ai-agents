"""The pre-push gate clears a raw-SQL finding only for proved constant SQL (issue #7876)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from scripts.validation import git_hook_policy as policy
from scripts.validation.semgrep_constant_sql import RAW_SQL_RULE_ID, is_constant_sql_finding

HEADER = 'import sqlite3\nTABLE = "rows"\nCOLUMNS = "a, b"\n'


def _finding(target: Path, first: int, last: int, **changes: object) -> dict[str, object]:
    return {
        "check_id": RAW_SQL_RULE_ID,
        "path": str(target),
        "start": {"line": first},
        "end": {"line": last},
        "extra": {"severity": "ERROR"},
        **changes,
    }


def _clears(tmp_path: Path, body: str, header: str = HEADER) -> bool:
    """Judge a finding that spans ``body``."""
    target = tmp_path / "source.py"
    target.write_text(header + body, encoding="utf-8", newline="\n")
    first = header.count("\n") + 1
    finding = _finding(target, first, first + body.count("\n"))
    return is_constant_sql_finding(finding, tmp_path)


@pytest.mark.parametrize(
    "body",
    [
        'c.execute(f"SELECT {COLUMNS} FROM {TABLE}")',
        'c.execute(f"SELECT {COLUMNS!s:>{10}} FROM rows")',
        'c.execute("SELECT a FROM " + TABLE)',
        'c.execute("SELECT %s FROM %s" % (COLUMNS, TABLE))',
        'c.execute("SELECT {} FROM {t}".format(COLUMNS, t=TABLE))',
        'c.execute(f"SELECT a FROM {TABLE} WHERE a = ?", (value,))',
        'dict(\n    c.execute(\n        f"SELECT a FROM {TABLE}"\n    )\n)',
        'QUERY: str = f"SELECT a FROM {TABLE}"\nc.execute(QUERY)',
        "def f(c):\n    q = 'SELECT ' + TABLE\n    c.execute(q)\n"
        "def g(c):\n    q = 'DELETE ' + TABLE\n    c.execute(q)",
    ],
)
def test_constant_sql_clears(tmp_path: Path, body: str) -> None:
    assert _clears(tmp_path, body)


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
        "c.execute(*names)",
        "c.execute()",
        "print(TABLE)",
    ],
)
def test_runtime_sql_keeps_blocking(tmp_path: Path, body: str) -> None:
    assert not _clears(tmp_path, body)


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
        "setattr(module, 'TABLE', name)",
        "module.__dict__['TABLE'] = name",
    ],
)
def test_any_other_binding_of_the_name_keeps_blocking(tmp_path: Path, binding: str) -> None:
    assert not _clears(tmp_path, 'c.execute(f"SELECT {TABLE}")', header=f"{HEADER}{binding}\n")


@pytest.mark.parametrize(
    "header",
    [
        "TABLE = OTHER\nOTHER = TABLE\n",
        "TABLE = TABLE + 'x'\n",
        "",
        "__TABLE = 'a'\nTABLE = __TABLE\n",
        "_A__T = 'a'\nTABLE = _A__T\n"
        "class A:\n    def f(self, v):\n        global __T\n        __T = v\n",
    ],
)
def test_unresolvable_names_keep_blocking(tmp_path: Path, header: str) -> None:
    assert not _clears(tmp_path, 'c.execute(f"SELECT {TABLE}")', header=header)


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
    tmp_path: Path, changes: dict[str, object]
) -> None:
    target = tmp_path / "source.py"
    target.write_text(f'{HEADER}c.execute(f"SELECT {{TABLE}}")\n', encoding="utf-8")
    assert is_constant_sql_finding(_finding(target, 4, 4), tmp_path)
    assert not is_constant_sql_finding(_finding(target, 4, 4, **changes), tmp_path)


@pytest.mark.parametrize(
    "source", [b"def broken(:\n", b"\xff\xfe\n", b"x = 1\0\n", b"-" * 100_000 + b"1\n"]
)
def test_unparseable_source_keeps_blocking(tmp_path: Path, source: bytes) -> None:
    target = tmp_path / "source.py"
    target.write_bytes(source)
    assert not is_constant_sql_finding(_finding(target, 1, 1), tmp_path)


def test_lone_carriage_return_keeps_blocking(tmp_path: Path) -> None:
    """Python counts a lone CR as a line end, so a decoy call could take the finding's line."""
    target = tmp_path / "source.py"
    target.write_bytes(b"#\rc.execute('a')\nc.execute(f'{name}')\n")
    assert not is_constant_sql_finding(_finding(target, 2, 2), tmp_path)
    target.write_bytes(b"T = 'a'\r\nc.execute(f'{T}')\r\n")
    assert is_constant_sql_finding(_finding(target, 2, 2), tmp_path)


@pytest.mark.parametrize(
    ("lines", "expected"), [((4,), 0), ((5,), 1), ((4, 5), 1)], ids=["constant", "runtime", "both"]
)
def test_gate_exit_follows_the_constant_proof(
    tmp_path: Path, lines: tuple[int, ...], expected: int
) -> None:
    target = tmp_path / "source.py"
    target.write_text(
        f'{HEADER}c.execute(f"SELECT {{TABLE}}")\nc.execute(f"SELECT {{name}}")\n', encoding="utf-8"
    )
    payload = {
        "errors": [],
        "paths": {"scanned": [str(target)]},
        "results": [_finding(target, line, line) for line in lines],
    }
    result = subprocess.CompletedProcess([], 1, json.dumps(payload), "")
    outcome = policy._verify_semgrep_targets(result, [str(target)], tmp_path)
    assert outcome.returncode == expected


@pytest.mark.parametrize(("name", "expected"), [("TABLE", 0), ("runtime", 1)])
def test_real_scanner_report_reaches_the_constant_proof(
    tmp_path: Path, name: str, expected: int
) -> None:
    """A local rule under the registry id pins the report shape the proof reads."""
    rule = {
        "id": RAW_SQL_RULE_ID,
        "languages": ["python"],
        "severity": "ERROR",
        "message": "SQL built from parts",
        "pattern": '$CONNECTION.execute(f"...{...}...", ...)',
    }
    # A bare relative config name keeps Semgrep from prefixing the rule id.
    (tmp_path / "rules.json").write_text(json.dumps({"rules": [rule]}), encoding="utf-8")
    target = tmp_path / "source.py"
    target.write_text(f'{HEADER}c.execute(f"SELECT a FROM {{{name}}}")\n', encoding="utf-8")
    result = subprocess.run(
        policy._semgrep_command("rules.json", [str(target)]),
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, **policy.SEMGREP_ENV},
        check=False,
        timeout=60,
    )
    assert [hit["check_id"] for hit in json.loads(result.stdout)["results"]] == [RAW_SQL_RULE_ID]
    outcome = policy._verify_semgrep_targets(result, [str(target)], tmp_path)
    assert outcome.returncode == expected, outcome.stderr
