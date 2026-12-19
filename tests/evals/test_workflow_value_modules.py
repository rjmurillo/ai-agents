"""Tests that MODULES.md names every Python file of `evals/workflow_value` and no missing one."""

from __future__ import annotations

import re

from evals.workflow_value import wv_freeze
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

ROOT = wv_freeze.HERE
MODULES = (ROOT / "MODULES.md").read_text(encoding="utf-8")
ROW = re.compile(r"^\| `([^`|]+\.(?:py|md))` \|", re.MULTILINE)


def _files() -> list[str]:
    found = (p for p in ROOT.rglob("*.py") if "__pycache__" not in p.parts)
    return sorted(p.relative_to(ROOT).as_posix() for p in found)


def test_every_python_file_has_a_modules_row() -> None:
    rows = set(ROW.findall(MODULES))
    verify_equal([name for name in _files() if name not in rows], [])


def test_every_modules_row_names_a_file_that_exists() -> None:
    verify_equal([n for n in ROW.findall(MODULES) if not (ROOT / n).is_file()], [])


def test_the_row_pattern_reads_a_row_and_skips_a_header() -> None:
    verify_equal(ROW.findall("| File | Role |\n|---|---|\n| `a/b.py` | x |"), ["a/b.py"])
    verify(not ROW.findall("| `fixtures/<name>/` | x |"))
