"""Pins that `windows_path_filter` parses and walks each file once (issues #5380, #7837).

The marked modules share most of their reach. Re-parsing a shared file for every
module tripled `test_windows_path_filter_repo.py`'s run time.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from pathlib import Path

import pytest

from scripts.ci import windows_path_filter as wpf


def test_a_file_shared_by_two_modules_is_parsed_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = {
        "tests/test_a.py": "import shared\nwindows_path = 1\n",
        "tests/test_b.py": "import shared\nwindows_path = 1\n",
        "lib/shared.py": "import leaf\n",
        "lib/leaf.py": "x = 1\n",
    }
    parsed: list[str] = []
    original = wpf._references

    def counting(path: str, repo_root: Path, inventory: wpf.Inventory) -> set[str]:
        parsed.append(path)
        return original(path, repo_root, inventory)

    monkeypatch.setattr(wpf, "_references", counting)

    for rel, text in files.items():
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    patterns = wpf.filter_patterns(tmp_path, files)

    assert "lib/leaf.py" in patterns["tests/test_a.py"]
    assert "lib/leaf.py" in patterns["tests/test_b.py"]
    assert sorted(parsed) == sorted(files)


_EVERY_NESTING = """
import top.level as alias
from pkg import one, two
@decorate("deco.py")
def f(a="default.py", *, b=-len("unary.py")) -> "returns.py":
    from inner import three
    x = [n for n in ("comp.py",) if n != "compare.py" and not "bool.py"]
    x[ROOT / "sub" / "script.py"] = {**{"key.py": lambda: "lambda.py"}}
    match x:
        case "case.py" | {"mapping.py": _}:
            return f"{x!r:>{'spec.py'}} text.py"
    try:
        yield (await_ := "walrus.py")
    except* OSError as exc:
        raise ValueError("raise.py") from exc
"""


def test_the_pruned_walk_keeps_every_node_that_can_name_a_file() -> None:
    """A node the walk drops is a file the reach misses, which is the unsafe side."""
    tree = ast.parse(_EVERY_NESTING)
    kept = (ast.Constant, ast.Import, ast.ImportFrom, ast.BinOp)

    walked = list(wpf._walk(tree))

    assert {id(n) for n in walked if isinstance(n, kept)} == {
        id(n) for n in ast.walk(tree) if isinstance(n, kept)
    }
    assert len(walked) == len({id(n) for n in walked}), "a node was visited twice"
    assert not [n for n in walked if isinstance(n, ast.Name)]


def test_names_reads_imports_literals_and_joined_runs_in_one_walk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    walks: list[ast.AST] = []
    original = wpf._walk

    def counting(tree: ast.AST) -> Iterable[ast.AST]:
        walks.append(tree)
        return original(tree)

    monkeypatch.setattr(wpf, "_walk", counting)

    modules, literals = wpf._names(ast.parse(_EVERY_NESTING))

    assert len(walks) == 1
    assert modules == {"top.level", "pkg", "pkg.one", "pkg.two", "inner", "inner.three"}
    assert {"sub/script.py", "script.py", "case.py", "spec.py", "returns.py"} <= literals


def test_an_empty_module_names_nothing() -> None:
    assert wpf._names(ast.parse("")) == (set(), set())
