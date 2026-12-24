"""Pins that `windows_path_filter` parses and walks each file once (issues #5380, #7837).

The marked modules share most of their reach. Re-parsing a shared file for every
module tripled `test_windows_path_filter_repo.py`'s run time. A walk that skips a
node to save time must not skip one that names a file.
"""

from __future__ import annotations

import ast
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


# Each `.py` name sits in a different kind of syntax node. Only the join signal can
# reach `joined.txt`: the basename rule skips that suffix.
_EVERY_NESTING = """
import top.level as alias
from pkg import one
@decorate("deco.py")
def f(a="default.py", *, b=-len("unary.py")) -> "returns.py":
    from inner import two
    x = [n for n in ("comp.py",) if n != "compare.py" and not "bool.py"]
    x[ROOT / "sub" / "joined.txt"] = {**{"key.py": lambda: "lambda.py"}}
    match x:
        case "case.py" | {"mapping.py": _}:
            return f"{x!r:>{'spec.py'}}text.py"
    try:
        yield (y := "walrus.py")
    except* OSError as exc:
        raise ValueError("raise.py") from exc
"""
_NAMED = (
    *("deco.py", "default.py", "unary.py", "returns.py", "comp.py", "compare.py", "bool.py"),
    *("key.py", "lambda.py", "case.py", "mapping.py", "spec.py", "text.py", "walrus.py"),
    *("raise.py", "sub/joined.txt", "top/level.py", "pkg/one.py", "inner/two.py"),
)


def _expect_reach(tmp_path: Path, source: str, expected: set[str]) -> None:
    """Fail the test, naming the files, when ``source`` does not reach ``expected``."""
    root = "tests/test_a.py"
    for rel in (root, *_NAMED, "unrelated.py"):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source if rel == root else "", encoding="utf-8")
    inventory = wpf.Inventory((root, *_NAMED, "unrelated.py"))

    reached = wpf.reach(tmp_path, root, inventory) - {root}

    if reached != expected:
        pytest.fail(f"missed {sorted(expected - reached)}, extra {sorted(reached - expected)}")


def test_a_file_named_in_any_syntax_node_is_reached(tmp_path: Path) -> None:
    _expect_reach(tmp_path, _EVERY_NESTING, set(_NAMED))


def test_variable_names_and_operators_reach_nothing(tmp_path: Path) -> None:
    _expect_reach(tmp_path, "unrelated = not -deco + level\n", set())


def test_an_empty_module_reaches_nothing(tmp_path: Path) -> None:
    _expect_reach(tmp_path, "", set())


def test_one_walk_feeds_every_signal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`ast.walk` calls `iter_child_nodes` too, so a second pass with either one counts."""
    root_visits: list[ast.AST] = []
    original = ast.iter_child_nodes

    def counting(node: ast.AST) -> list[ast.AST]:
        if isinstance(node, ast.Module) and node.body:
            root_visits.append(node)
        return list(original(node))

    monkeypatch.setattr(ast, "iter_child_nodes", counting)

    _expect_reach(tmp_path, _EVERY_NESTING, set(_NAMED))

    if len(root_visits) != 1:
        pytest.fail(f"walked the tree {len(root_visits)} times")
