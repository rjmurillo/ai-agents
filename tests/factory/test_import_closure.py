"""Every repo module the loop imports is a protected path.

The loop code runs with the trusted ref's blueprint. A candidate branch that edits an
imported helper changes what the loop does without touching ``scripts/factory``. The
closure below follows repo-local imports only, including imports inside functions and
``TYPE_CHECKING`` blocks.
"""

from __future__ import annotations

import ast
from importlib.machinery import all_suffixes
from pathlib import Path

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import DEFAULT_BLUEPRINT
from scripts.factory.loop_paths import match_protected
from tests.factory.factory_helpers import check_equal, check_in, check_true

REPO = Path(__file__).resolve().parents[2]
LOCAL_ROOTS = ("scripts", ".claude", "src")
PATTERNS = load_blueprint(DEFAULT_BLUEPRINT)["config"]["protected_paths"]
FACTORY_FILES = sorted((REPO / "scripts" / "factory").glob("*.py"))
# The loop merges its own pull requests, so a weaker grader would grade all later ones.
GRADER_FILES = [
    *sorted((REPO / "scripts" / "grading").glob("*.py")),
    *sorted((REPO / "scripts" / "testing").glob("*.py")),
]
# The judge finds the problems that the loop fixes and measures if a fix worked.
JUDGE_FILES = sorted((REPO / "scripts" / "friction_judge").glob("*.py"))
ENTRY_FILES = [
    *FACTORY_FILES,
    *GRADER_FILES,
    *JUDGE_FILES,
    REPO / "scripts" / "ci" / "merge_tree_materialization.py",
]


def _is_local(path: Path) -> bool:
    relative = path.relative_to(REPO).parts
    return bool(relative) and relative[0] in LOCAL_ROOTS


def _module_files(dotted: str) -> list[Path]:
    """Return the files that run when a dotted name is imported, parents included.

    Returns:
        The existing package and module files, shallowest first.
    """
    parts = dotted.split(".")
    bases = [REPO.joinpath(*parts[:depth]) for depth in range(1, len(parts) + 1)]
    candidates = [
        path for base in bases for path in (base / "__init__.py", base.with_suffix(".py"))
    ]
    return [path for path in candidates if path.is_file()]


def _package_of(path: Path) -> list[str]:
    """Return the package parts a relative import in ``path`` starts from.

    Returns:
        The directory parts of the file, relative to the repository root.
    """
    parts = list(path.relative_to(REPO).with_suffix("").parts)
    return parts[:-1]


def _imported_names(path: Path) -> list[str]:
    """Return the dotted names a file imports, with ``from`` targets as submodule guesses.

    Returns:
        Absolute dotted names, including imports inside functions and ``TYPE_CHECKING`` blocks.
    """
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            package = _package_of(path)
            anchor = package[: len(package) - (node.level - 1)] if node.level else []
            base = ".".join([*anchor, *([node.module] if node.module else [])])
            names.append(base)
            names.extend(f"{base}.{alias.name}" for alias in node.names)
    return [name for name in names if name]


def import_closure(entries: list[Path]) -> set[str]:
    """Follow repo-local imports from the entry files.

    Returns:
        The repo-relative paths of the entries and every repo-local module they import.
    """
    seen: set[Path] = set()
    pending = list(entries)
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        for name in _imported_names(current):
            pending.extend(path for path in _module_files(name) if _is_local(path))
    return {path.relative_to(REPO).as_posix() for path in seen}


def test_every_repo_module_the_loop_imports_is_protected() -> None:
    closure = sorted(import_closure(ENTRY_FILES))
    unprotected = [path for path in closure if match_protected(path, PATTERNS) is None]
    check_equal(unprotected, [], "imported files outside protected_paths")


def test_the_job_setup_that_the_grader_runs_with_is_protected() -> None:
    action = ".github/actions/setup-code-env/action.yml"
    check_true("the setup action exists", holds=(REPO / action).is_file())
    check_equal(match_protected(action, PATTERNS), ".github/actions/**", "pattern")


def test_the_judge_that_measures_the_fixes_is_protected() -> None:
    judge = "scripts/friction_judge/recount.py"
    check_true("the judge module exists", holds=(REPO / judge).is_file())
    check_equal(match_protected(judge, PATTERNS), "scripts/friction_judge/**", "pattern")


def _shadowing_files(dotted: str) -> list[str]:
    """Name the absent files that would run if a branch added them.

    A directory without ``__init__.py`` is a namespace package. Python prefers an
    initializer in it, or a module of the same name beside it. Python also prefers a
    package over a module file of the same name, and a compiled module over a source one.
    The bare module path counts too, because a symlink there can stand in for a package.

    Returns:
        The repo-relative paths, for each part of the dotted path.
    """
    parts = dotted.split(".")
    bases = [REPO.joinpath(*parts[:depth]) for depth in range(1, len(parts) + 1)]
    open_bases = [b for b in bases if b.is_dir() and not (b / "__init__.py").exists()]
    modules = [b for b in bases if b.with_suffix(".py").is_file()]
    stems = [*open_bases, *modules, *(b / "__init__" for b in bases if b.is_dir())]
    stems += [b / "__init__" for b in modules]
    files = [Path(f"{stem}{suffix}") for stem in stems for suffix in all_suffixes()]
    return [path.relative_to(REPO).as_posix() for path in [*files, *modules] if not path.exists()]


def test_every_file_that_could_shadow_a_loop_import_is_protected() -> None:
    names = {
        name
        for path in import_closure(ENTRY_FILES)
        for name in _imported_names(REPO / path)
        if name.split(".")[0] in LOCAL_ROOTS
    }
    shadows = sorted({path for name in names for path in _shadowing_files(name)})
    check_in("src/__init__.py", shadows, "shadowing files")
    unprotected = [path for path in shadows if match_protected(path, PATTERNS) is None]
    check_equal(unprotected, [], "shadowing files outside protected_paths")


def test_the_closure_reaches_helpers_outside_the_factory_directory() -> None:
    closure = import_closure(ENTRY_FILES)
    check_in("scripts/ci/merge_tree_materialization.py", closure, "closure")
    check_in("scripts/__init__.py", closure, "closure")
    # A renamed directory would empty its glob and drop its files from the checks.
    check_in("scripts/grading/run.py", closure, "closure")
    check_in("scripts/testing/system_temp_git_guard.py", closure, "closure")
    check_in("scripts/friction_judge/recount.py", closure, "closure")


def test_the_closure_follows_absolute_imports_of_a_factory_module() -> None:
    names = _imported_names(REPO / "scripts" / "factory" / "loop_paths.py")
    check_in("scripts.ci.merge_tree_materialization", names, "names")
    check_in("scripts.factory.loop_core", names, "names")
