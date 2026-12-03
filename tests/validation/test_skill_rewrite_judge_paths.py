"""``_JUDGE_PATHS`` covers the first-party import closure of the evidence check.

A gated change may not edit the code that judges it. ``_JUDGE_PATHS`` lists that code
by hand, so a new import in a judged module could fall outside the list unseen. These
tests recompute the closure from ``check_skill_rewrite_evidence.py`` with ``ast`` and
fail on any module the list does not cover.
"""

from __future__ import annotations

import ast
from pathlib import Path

from tests.validation.skill_rewrite_helpers import checker

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CHECK = "scripts/validation/check_skill_rewrite_evidence.py"
# Directories the check puts on sys.path: its own directory (check_skill_rewrite_evidence.py)
# and the skillopt scripts (skill_rewrite_receipt.py). A bare import resolves in the importer's
# directory first, then in these, then at the repository root.
_EXTRA_DIRS = ("scripts/validation", "src/claude/skills/skillopt/scripts", ".")


def _resolve(repo: Path, importer: str, module: str) -> str | None:
    """The repo-relative file a ``module`` import loads from *importer*, or None."""
    if not module:
        return None
    parts = module.split(".")
    dirs = ["."] if parts[0] == "scripts" else [str(Path(importer).parent), *_EXTRA_DIRS]
    for base in dirs:
        stem = Path(base).joinpath(*parts)
        for candidate in (stem.with_suffix(".py"), stem / "__init__.py"):
            if (repo / candidate).is_file():
                return candidate.as_posix()
    return None


def _imports(repo: Path, importer: str) -> set[str]:
    """First-party files that *importer* imports, with the package inits Python also runs."""
    tree = ast.parse((repo / importer).read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            base = node.module or ""
            modules = [base, *(f"{base}.{a.name}" for a in node.names)]
        else:
            continue
        for module in modules:
            hit = _resolve(repo, importer, module)
            if hit:
                found.add(hit)
            parts = module.split(".")
            for end in range(1, len(parts)):
                init = _resolve(repo, importer, ".".join(parts[:end]))
                if init and init.endswith("__init__.py"):
                    found.add(init)
    return found


def import_closure(repo: Path, root: str) -> set[str]:
    """Every first-party file reachable from *root* through imports, *root* included."""
    seen: set[str] = set()
    todo = [root]
    while todo:
        current = todo.pop()
        if current not in seen:
            seen.add(current)
            todo.extend(_imports(repo, current))
    return seen


def uncovered(closure: set[str], judge_paths: tuple[str, ...]) -> list[str]:
    """Closure files that no ``_JUDGE_PATHS`` entry matches, with the check's own prefix rule."""
    return sorted(p for p in closure if not p.startswith(judge_paths))


class TestJudgePathsCoverImportClosure:
    def test_judge_paths_cover_every_imported_module(self) -> None:
        closure = import_closure(_REPO_ROOT, _CHECK)
        assert uncovered(closure, checker._JUDGE_PATHS) == []

    def test_closure_reaches_the_known_deep_imports(self) -> None:
        closure = import_closure(_REPO_ROOT, _CHECK)
        assert "scripts/validation/skill_rewrite_receipt.py" in closure
        assert "src/claude/skills/skillopt/scripts/_skillopt_evidence_receipt.py" in closure
        assert "scripts/validation/windows_pipes.py" in closure

    def test_new_import_outside_the_list_is_reported(self, tmp_path: Path) -> None:
        (tmp_path / "scripts/validation").mkdir(parents=True)
        (tmp_path / "scripts/validation/judged.py").write_text("import new_mod\n", encoding="utf-8")
        (tmp_path / "scripts/validation/new_mod.py").write_text("X = 1\n", encoding="utf-8")
        closure = import_closure(tmp_path, "scripts/validation/judged.py")
        assert uncovered(closure, ("scripts/validation/judged.py",)) == [
            "scripts/validation/new_mod.py"
        ]

    def test_entry_for_the_new_import_clears_the_report(self, tmp_path: Path) -> None:
        (tmp_path / "scripts/validation").mkdir(parents=True)
        (tmp_path / "scripts/validation/judged.py").write_text(
            "from scripts.validation import new_mod\n", encoding="utf-8"
        )
        (tmp_path / "scripts/validation/new_mod.py").write_text("X = 1\n", encoding="utf-8")
        (tmp_path / "scripts/validation/__init__.py").write_text("", encoding="utf-8")
        (tmp_path / "scripts/__init__.py").write_text("", encoding="utf-8")
        closure = import_closure(tmp_path, "scripts/validation/judged.py")
        judge = (
            "scripts/__init__.py",
            "scripts/validation/__init__.py",
            "scripts/validation/judged.py",
            "scripts/validation/new_mod.py",
        )
        assert uncovered(closure, judge) == []
