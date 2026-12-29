"""``JUDGE_PATHS`` covers the first-party import closure of the evidence check and runner.

A gated change may not edit the code that judges it. ``JUDGE_PATHS`` lists that code
by hand, so a new import in a judged module could fall outside the list unseen. These
tests recompute the closure with ``ast`` from ``check_skill_rewrite_evidence.py`` and
from the runner ``eval-prompt-change.py``, and fail on any module the list does not cover.

The walk fails closed. A relative import, an ``importlib`` or ``runpy`` import, an
``__import__`` or ``exec`` name, a ``sys`` alias (``from sys import path``, ``import sys
as s``), a ``sys.path`` change that is not listed, a binding of a pinned path name other than
its pinned definition, or a missing pinned definition stops the test. Known gaps include:
``eval``, ``compile``, and ``getattr`` or ``sys.modules`` access to ``sys.path``; a ``sys.path``
alias by assignment (``p = sys.path``); ``site.addsitedir``; ``setattr(sys, "path", ...)``;
``os.sys.path``; and ``sys.path.__setitem__``. The walk does not follow these.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TypeVar

import pytest

from tests.validation.skill_rewrite_helpers import checker

_T = TypeVar("_T")
_REPO_ROOT = Path(__file__).resolve().parents[2]
_CHECK = "scripts/validation/check_skill_rewrite_evidence.py"
_RUNNER = "scripts/eval/eval-prompt-change.py"
_JUDGED = "scripts/validation/judged.py"
# The only ``sys.path`` changes the closure files make, by importer, as ``ast.unparse`` text.
# Any other change, in any file, fails the walk. They add three directories. The resolver tries
# the importer's directory, then each directory of _EXTRA_DIRS. It does not model the real
# ``sys.path`` order. Python itself adds ``scripts/eval``, the directory of the runner.
_PATH_STATEMENTS = {
    "scripts/validation/check_skill_rewrite_evidence.py": (
        "sys.path.insert(0, str(Path(__file__).resolve().parent))",
        "sys.path.insert(0, str(Path(__file__).resolve().parents[2]))",
    ),
    "scripts/validation/checks_common.py": ("sys.path.insert(0, str(_SCRIPT_DIR))",),
    "scripts/validation/skill_rewrite_agent_stats.py": (
        "sys.path.insert(0, str(_SKILLOPT_SCRIPTS))",
    ),
    "scripts/validation/skill_rewrite_case_stats.py": (
        "sys.path.insert(0, str(_SKILLOPT_SCRIPTS))",
    ),
    "scripts/validation/skill_rewrite_receipt.py": ("sys.path.insert(0, str(_SKILLOPT_SCRIPTS))",),
    "scripts/validation/skill_rewrite_skills.py": (
        "sys.path[:0] = [p for p in (str(_REPO_ROOT),) if p not in sys.path]",
    ),
}
# The definitions of the names those statements use, by importer, as ``ast.unparse`` text.
# A changed definition moves the directory that a listed statement adds to ``sys.path``.
_PATH_DEFS = {
    "scripts/validation/checks_common.py": {"_SCRIPT_DIR": "Path(__file__).resolve().parent"},
    "scripts/validation/skill_rewrite_agent_stats.py": {
        "_SKILLOPT_SCRIPTS": (
            "Path(__file__).resolve().parents[2] / 'src/claude/skills/skillopt/scripts'"
        ),
    },
    "scripts/validation/skill_rewrite_case_stats.py": {
        "_SKILLOPT_SCRIPTS": (
            "Path(__file__).resolve().parents[2] / 'src/claude/skills/skillopt/scripts'"
        ),
    },
    "scripts/validation/skill_rewrite_receipt.py": {
        "_SKILLOPT_SCRIPTS": (
            "Path(__file__).resolve().parents[2] / 'src/claude/skills/skillopt/scripts'"
        ),
    },
    "scripts/validation/skill_rewrite_skills.py": {
        "_REPO_ROOT": "Path(__file__).resolve().parents[2]",
    },
}
_SCRIPT_DIR_DEF = "_SCRIPT_DIR = Path(__file__).resolve().parent\n"
_EXTRA_DIRS = ("scripts/validation", "src/claude/skills/skillopt/scripts", "scripts/eval", ".")
_PATH_CALLS = {"sys.path.insert", "sys.path.append", "sys.path.extend"}


def _expect(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _resolve(repo: Path, importer: str, module: str) -> str | None:
    """Find the repo-relative file that a ``module`` import loads from *importer*.

    Returns:
        The file path, or None when the module is not first-party.
    """
    parts = module.split(".")
    dirs = ["."] if parts[0] == "scripts" else [str(Path(importer).parent), *_EXTRA_DIRS]
    candidates = (
        candidate
        for base in dirs
        for candidate in (
            Path(base).joinpath(*parts) / "__init__.py",
            Path(base).joinpath(*parts).with_suffix(".py"),
        )
    )
    return next((c.as_posix() for c in candidates if module and (repo / c).is_file()), None)


def _bad_path_change(importer: str, node: ast.AST) -> bool:
    """Tell whether *node* is a ``sys.path`` change that ``_PATH_STATEMENTS`` does not list.

    Returns:
        True when the change is not a listed statement of *importer*.
    """
    if isinstance(node, ast.Call):
        changes = ast.unparse(node.func) in _PATH_CALLS
    elif isinstance(node, ast.Assign | ast.AugAssign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        changes = any(ast.unparse(t).startswith("sys.path") for t in targets)
    else:
        changes = False
    return changes and ast.unparse(node) not in _PATH_STATEMENTS.get(importer, ())


def _bound_names(node: ast.AST) -> set[str]:
    """List the names that the AST *node* binds, in any binding form.

    Covers assignment, walrus, ``for`` and comprehension targets, ``with`` and ``except`` names,
    imports, ``match`` captures, ``def`` and ``class`` names, parameters, ``global``,
    ``nonlocal``, and ``del``.

    Returns:
        The bound names, or an empty set when *node* binds nothing.
    """
    match node:
        case ast.Name(id=name, ctx=ast.Store() | ast.Del()):
            return {name}
        case ast.alias(name=name, asname=asname):
            return {asname or name.split(".")[0]}
        case (
            ast.ExceptHandler(name=str() as name)
            | ast.MatchAs(name=str() as name)
            | ast.MatchStar(name=str() as name)
            | ast.MatchMapping(rest=str() as name)
            | ast.FunctionDef(name=name)
            | ast.AsyncFunctionDef(name=name)
            | ast.ClassDef(name=name)
            | ast.arg(arg=name)
            | ast.TypeVar(name=name)
            | ast.ParamSpec(name=name)
            | ast.TypeVarTuple(name=name)
        ):
            return {name}
        case ast.Global(names=names) | ast.Nonlocal(names=names):
            return set(names)
        case _:
            return set()


def _path_def_problems(importer: str, tree: ast.Module) -> list[str]:
    """List the ways that *tree* departs from the pinned definitions of ``_PATH_DEFS``.

    A pinned name may be bound once, by its exact module-level assignment. Any other binding
    fails, and so does a missing pinned definition.

    Returns:
        One message per departure, or an empty list when *importer* matches its pins.
    """
    pinned = _PATH_DEFS.get(importer) or {}
    listed = {f"{name} = {value}": name for name, value in pinned.items()}
    exempt: dict[str, ast.expr] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and (name := listed.get(ast.unparse(stmt))):
            exempt.setdefault(name, stmt.targets[0])
    exempt_ids = {id(target) for target in exempt.values()}
    problems = [
        f"{importer}:{getattr(node, 'lineno', 0)}: path name definition outside _PATH_DEFS"
        for node in ast.walk(tree)
        if _bound_names(node) & pinned.keys() and id(node) not in exempt_ids
    ]
    problems += [
        f"{importer}: path name definition missing: {name}" for name in pinned if name not in exempt
    ]
    return problems


def _import_reason(node: ast.AST) -> str:
    """Say why the walk cannot follow the import statement *node*.

    Returns:
        The reason, or an empty string when the walk can follow the import.
    """
    if isinstance(node, ast.ImportFrom) and node.level:
        return "relative import"
    if isinstance(node, ast.Import):
        roots = {a.name.split(".")[0] for a in node.names}
        if any(a.name == "sys" and a.asname for a in node.names):
            return "sys alias import"
    elif isinstance(node, ast.ImportFrom):
        roots = {(node.module or "").split(".")[0]}
        if roots == {"sys"} and any(a.name in {"path", "*"} for a in node.names):
            return "sys alias import"
    else:
        return ""
    for loader in ("importlib", "runpy"):
        if loader in roots:
            return f"{loader} import"
    return ""


def _reason(importer: str, node: ast.AST) -> str:
    """Say why the walk cannot follow *node* in *importer*.

    Returns:
        The reason, or an empty string when the walk can follow the node.
    """
    if reason := _import_reason(node):
        return reason
    if isinstance(node, ast.Name) and node.id in {"__import__", "exec"}:
        return f"{node.id} call"
    return "sys.path change outside _PATH_STATEMENTS" if _bad_path_change(importer, node) else ""


def _modules(node: ast.AST) -> list[str]:
    """List the module names that an import statement *node* names.

    Returns:
        The names, or an empty list when *node* is not an import.
    """
    match node:
        case ast.Import():
            return [a.name for a in node.names]
        case ast.ImportFrom():
            base = node.module or ""
            return [base, *(f"{base}.{a.name}" for a in node.names)]
        case _:
            return []


def _files(repo: Path, importer: str, module: str) -> set[str]:
    """Find the file of *module* and the package inits that Python runs before it.

    Returns:
        The repo-relative paths of the first-party files.
    """
    parts = module.split(".")
    names = [".".join(parts[:end]) for end in range(1, len(parts))]
    inits = {
        i for i in (_resolve(repo, importer, n) for n in names) if i and i.endswith("__init__.py")
    }
    hit = _resolve(repo, importer, module)
    return inits | ({hit} if hit else set())


def _imports(repo: Path, importer: str) -> set[str]:
    """Find the first-party files that *importer* imports, with the package inits Python runs.

    Returns:
        The repo-relative paths of those files.
    """
    tree = ast.parse((repo / importer).read_text(encoding="utf-8"))
    problems = [
        f"{importer}:{getattr(node, 'lineno', 0)}: {reason}"
        for node in ast.walk(tree)
        if (reason := _reason(importer, node))
    ]
    problems += _path_def_problems(importer, tree)
    if problems:
        pytest.fail("the import walk cannot follow: " + "; ".join(problems))
    found: set[str] = set()
    for node in ast.walk(tree):
        for module in _modules(node):
            found |= _files(repo, importer, module)
    return found


def import_closure(repo: Path, root: str) -> set[str]:
    """Find every first-party file reachable from *root* through imports.

    Returns:
        The repo-relative paths, *root* included.
    """
    seen: set[str] = set()
    todo = [root]
    while todo:
        current = todo.pop()
        if current not in seen:
            seen.add(current)
            todo.extend(_imports(repo, current))
    return seen


def uncovered(closure: set[str], judge_paths: tuple[str, ...]) -> list[str]:
    """Find the closure files that no ``JUDGE_PATHS`` entry matches, by the check's prefix rule.

    Returns:
        The sorted paths that no entry covers.
    """
    return sorted(p for p in closure if not p.startswith(judge_paths))


def _judged(tmp_path: Path, source: str, name: str = "judged.py") -> Path:
    """Build a repository with *name* holding *source* and an unlisted ``new_mod.py``.

    Returns:
        The repository root.
    """
    (tmp_path / "scripts/validation").mkdir(parents=True)
    (tmp_path / "scripts/validation" / name).write_text(source, encoding="utf-8")
    (tmp_path / "scripts/validation/new_mod.py").write_text("X = 1\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("root", [_CHECK, _RUNNER])
def test_judge_paths_cover_every_imported_module(root: str) -> None:
    # The runner is excluded: it is not in JUDGE_PATHS. The check script stays covered.
    closure = import_closure(_REPO_ROOT, root) - {_RUNNER}
    _expect(uncovered(closure, checker.JUDGE_PATHS), [])


def test_a_module_added_to_the_skillopt_import_directory_is_frozen() -> None:
    """The stats modules put that directory on sys.path ahead of this one (CWE-427).

    A same-named file there would replace a gate module, so the whole directory is a judge path.
    """
    shadow = {"src/claude/skills/skillopt/scripts/skill_rewrite_case_stats.py"}
    _expect(uncovered(shadow, checker.JUDGE_PATHS), [])


def test_closure_reaches_the_known_deep_imports() -> None:
    check = import_closure(_REPO_ROOT, _CHECK)
    runner = import_closure(_REPO_ROOT, _RUNNER)
    deep = {
        "scripts/validation/skill_rewrite_receipt.py",
        "src/claude/skills/skillopt/scripts/_skillopt_evidence_receipt.py",
        "scripts/validation/windows_pipes.py",
    }
    _expect(sorted(deep - check), [])
    # Only a module of the same package imports the schema, by the package name.
    reached = {"scripts/eval/_providers.py", "scripts/eval/eval_transport/schema.py"}
    _expect(sorted(reached - runner), [])


def test_new_import_outside_the_list_is_reported(tmp_path: Path) -> None:
    root = _judged(tmp_path, "import new_mod\n")
    closure = import_closure(root, _JUDGED)
    _expect(uncovered(closure, (_JUDGED,)), ["scripts/validation/new_mod.py"])


def test_entry_for_the_new_import_clears_the_report(tmp_path: Path) -> None:
    root = _judged(tmp_path, "from scripts.validation import new_mod\n")
    (root / "scripts/validation/__init__.py").write_text("", encoding="utf-8")
    (root / "scripts/__init__.py").write_text("", encoding="utf-8")
    closure = import_closure(root, _JUDGED)
    judge = (
        "scripts/__init__.py",
        "scripts/validation/__init__.py",
        _JUDGED,
        "scripts/validation/new_mod.py",
    )
    _expect(uncovered(closure, judge), [])


def test_package_wins_over_a_module_of_the_same_name(tmp_path: Path) -> None:
    # Python loads the regular package before a same-named module in the same directory.
    root = _judged(tmp_path, "import scripts.example\n")
    (root / "scripts/example.py").write_text("X = 1\n", encoding="utf-8")
    (root / "scripts/example").mkdir()
    (root / "scripts/example/__init__.py").write_text("X = 2\n", encoding="utf-8")
    closure = import_closure(root, _JUDGED)
    _expect(sorted(closure), ["scripts/example/__init__.py", _JUDGED])


def test_listed_sys_path_statement_is_followed(tmp_path: Path) -> None:
    source = f"import sys\n{_SCRIPT_DIR_DEF}sys.path.insert(0, str(_SCRIPT_DIR))\nimport new_mod\n"
    root = _judged(tmp_path, source, "checks_common.py")
    closure = import_closure(root, "scripts/validation/checks_common.py")
    _expect(
        uncovered(closure, ("scripts/validation/checks_common.py",)),
        ["scripts/validation/new_mod.py"],
    )


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        ("from .new_mod import X\n", "relative import"),
        ("from . import new_mod\n", "relative import"),
        ("import importlib\nimportlib.import_module('new_mod')\n", "importlib import"),
        ("from importlib.util import spec_from_file_location\n", "importlib import"),
        ("__import__('new_mod')\n", "__import__ call"),
        ("import sys\nsys.path.insert(0, 'scripts/other')\n", "sys.path change"),
        ("import sys\nsys.path.append(str(_OTHER_DIR))\n", "sys.path change"),
        ("import sys\nsys.path[:0] = [str(_OTHER_DIR)]\n", "sys.path change"),
        # A known variable joined to a new directory is not a listed statement.
        (
            "import sys\nsys.path.insert(0, str(_REPO_ROOT / 'scripts' / 'other'))\n",
            "sys.path change",
        ),
        # A listed statement of another file is not listed for this one.
        ("import sys\nsys.path.insert(0, str(_SCRIPT_DIR))\n", "sys.path change"),
        ("import sys\nsys.path += [str(_SCRIPT_DIR)]\n", "sys.path change"),
        ("import sys\nsys.path = [str(_SCRIPT_DIR)]\n", "sys.path change"),
        ("from sys import path\npath.insert(0, 'scripts/other')\n", "sys alias import"),
        ("from sys import *\n", "sys alias import"),
        ("import sys as s\ns.path.insert(0, 'scripts/other')\n", "sys alias import"),
        ("import runpy\nrunpy.run_path('scripts/other.py')\n", "runpy import"),
        ("from runpy import run_path\n", "runpy import"),
        ("exec(open('scripts/other.py').read())\n", "exec call"),
    ],
)
def test_import_form_the_walk_cannot_follow_fails_the_test(
    tmp_path: Path, source: str, reason: str
) -> None:
    root = _judged(tmp_path, source)
    with pytest.raises(pytest.fail.Exception, match=reason):
        import_closure(root, _JUDGED)


@pytest.mark.parametrize(
    "source",
    [
        # A changed definition moves the directory that the listed insert adds.
        "_SCRIPT_DIR = Path(__file__).resolve().parents[1] / 'other'\n",
        # An extra rebinding after the listed definition.
        _SCRIPT_DIR_DEF + "_SCRIPT_DIR = Path('other')\n",
        _SCRIPT_DIR_DEF + "_SCRIPT_DIR /= 'other'\n",
        _SCRIPT_DIR_DEF + _SCRIPT_DIR_DEF,
        "_SCRIPT_DIR, _X = Path('other'), 1\n",
        # The definition is removed and the name comes from another module.
        "from pre_pr_console import _SCRIPT_DIR\n",
    ],
)
def test_changed_definition_of_a_listed_path_name_fails_the_test(
    tmp_path: Path, source: str
) -> None:
    root = _judged(tmp_path, source, "checks_common.py")
    with pytest.raises(pytest.fail.Exception, match="path name definition"):
        import_closure(root, "scripts/validation/checks_common.py")


@pytest.mark.parametrize(
    "binding",
    [
        "from pre_pr_console import _SCRIPT_DIR\n",
        "from pre_pr_console import x as _SCRIPT_DIR\n",
        "import x as _SCRIPT_DIR\n",
        "import _SCRIPT_DIR.sub\n",
        "with open(p) as _SCRIPT_DIR:\n    pass\n",
        "try:\n    pass\nexcept Exception as _SCRIPT_DIR:\n    pass\n",
        "match p:\n    case _SCRIPT_DIR:\n        pass\n",
        "match p:\n    case [*_SCRIPT_DIR]:\n        pass\n",
        "match p:\n    case {**_SCRIPT_DIR}:\n        pass\n",
        "def _SCRIPT_DIR():\n    pass\n",
        "class _SCRIPT_DIR:\n    pass\n",
        "def f(_SCRIPT_DIR):\n    pass\n",
        "def f():\n    global _SCRIPT_DIR\n",
        "def f():\n    def g():\n        nonlocal _SCRIPT_DIR\n",
        "for _SCRIPT_DIR in p:\n    pass\n",
        "_X = [1 for _SCRIPT_DIR in p]\n",
        "(_SCRIPT_DIR := 1)\n",
        "_SCRIPT_DIR: int = 1\n",
        "del _SCRIPT_DIR\n",
    ],
)
def test_any_binding_of_a_listed_path_name_fails_the_test(tmp_path: Path, binding: str) -> None:
    root = _judged(tmp_path, _SCRIPT_DIR_DEF + binding, "checks_common.py")
    with pytest.raises(pytest.fail.Exception, match="outside _PATH_DEFS"):
        import_closure(root, "scripts/validation/checks_common.py")


@pytest.mark.parametrize(
    ("name", "source"),
    [
        ("checks_common.py", "X = 1\n"),
        ("skill_rewrite_skills.py", "X = 1\n"),
        ("skill_rewrite_receipt.py", "import sys\n"),
    ],
)
def test_missing_definition_of_a_listed_path_name_fails_the_test(
    tmp_path: Path, name: str, source: str
) -> None:
    root = _judged(tmp_path, source, name)
    with pytest.raises(pytest.fail.Exception, match="definition missing"):
        import_closure(root, f"scripts/validation/{name}")
