"""Every importer of md_link_parse uses one module name.

Under the mypy gate, scripts/validation is on MYPYPATH and the repository root
is a package base. A bare ``md_link_parse`` import next to a
``scripts.validation.md_link_parse`` import gives one file two module names,
and mypy stops with "Source file found twice under different module names".
PR #8361 moved md_anchors.py to the package name and left three bare imports.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from tests.require_support import require_equal as verify_equal

REPO_ROOT = Path(__file__).resolve().parents[2]


def _bare_imports(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        node.lineno
        for node in ast.walk(tree)
        if (isinstance(node, ast.ImportFrom) and node.module == "md_link_parse")
        or (isinstance(node, ast.Import) and any(a.name == "md_link_parse" for a in node.names))
    ]


def _tracked_script_sources() -> list[str]:
    # Tracked files only: a git-ignored .venv under scripts/ holds third-party
    # packages that mypy never sees and this check must not parse.
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", "scripts/*.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    return sorted(name for name in result.stdout.split("\0") if name)


def test_no_script_imports_md_link_parse_by_its_bare_name() -> None:
    found = [
        f"{name}:{line}"
        for name in _tracked_script_sources()
        for line in _bare_imports(REPO_ROOT / name)
    ]
    verify_equal(found, [])


def test_the_check_sees_a_bare_import(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text("from md_link_parse import LINK\nimport md_link_parse\n", encoding="utf-8")
    verify_equal(_bare_imports(sample), [1, 2])
