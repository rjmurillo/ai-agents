"""Tests that the jail module does not import the forge server, so no import is deferred."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TYPE_CHECKING

from evals.workflow_value import wv_forge_entry, wv_forge_server, wv_jail
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    import types


def _tree(module: types.ModuleType) -> ast.Module:
    return ast.parse(Path(module.__file__ or "").read_text(encoding="utf-8"))


def _imported(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.update(alias.name for alias in node.names)
            names.add(node.module or "")
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


def test_the_jail_module_does_not_import_the_forge_server() -> None:
    verify("wv_forge_server" not in _imported(_tree(wv_jail)))


def test_the_forge_entry_imports_the_jail_at_the_top_of_the_module() -> None:
    tree = _tree(wv_forge_entry)
    top = {
        alias.name for node in tree.body if isinstance(node, ast.ImportFrom) for alias in node.names
    }
    verify({"JailSpace", "jail_command"} <= top, str(sorted(top)))
    nested = [
        node
        for func in ast.walk(tree)
        if isinstance(func, ast.FunctionDef)
        for node in ast.walk(func)
        if isinstance(node, ast.Import | ast.ImportFrom)
    ]
    verify_equal(nested, [])


def test_the_server_and_the_jail_name_one_forge_folder() -> None:
    verify_equal(wv_forge_server.JAIL_DIR, wv_jail.FORGE_JAIL_DIR)
