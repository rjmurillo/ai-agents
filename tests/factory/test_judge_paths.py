"""Which paths the factory judge may not rule on, by the name of the path."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest

from scripts.factory import factory_ruling
from tests.factory.factory_helpers import check_equal, check_flag, check_in

SCRIPTS = "src/claude/skills/github/scripts/"


@pytest.mark.parametrize(
    "path",
    [
        "scripts/factory/judge_cases.py",
        # A start by file path searches the folder of the program first.
        "scripts/factory/json.py",
        # Python can run a compiled file without a look at its source.
        "scripts/factory/__pycache__/factory_ruling.cpython-314.pyc",
        "scripts/recheck/__pycache__/tools.cpython-314.pyc",
        "scripts/factory/inner/judge_runs.py",
        "tests/factory/inner/test_judge_runs.py",
        ".project-toolkit/factory/improvement-loop/proof/judge/README.md",
        # An entry here lets a red check pass in the judge's first step.
        ".project-toolkit/pr-checks/dispositions.json",
        ".project-toolkit/pr-checks/new.json",
        # The judge reads a case with these scripts, so the whole folder is June's.
        f"{SCRIPTS}actions/get_workflow_runs.py",
        f"{SCRIPTS}issue/get_issue_context.py",
        f"{SCRIPTS}milestone/get_latest_semantic_milestone.py",
        f"{SCRIPTS}notifications/get_actionable_items.py",
        f"{SCRIPTS}pr/close_pr.py",
        f"{SCRIPTS}pr/get_pr_context.py",
        f"{SCRIPTS}reactions/review_thread_lookup.py",
        f"{SCRIPTS}repo/get_branch_protection.py",
        f"{SCRIPTS}url/url_validation.py",
        f"{SCRIPTS}utils/extract_github_context.py",
        # It would load in place of the module of these scripts.
        "src/claude/lib/pr_context_helpers.py",
        # The `linkify_it` of some hosts loads it, and the test below reads only this environment.
        "src/claude/lib/uc_micro/__init__.py",
    ],
)
def test_the_judge_does_not_rule_on_its_own_exam(path: str) -> None:
    check_flag(factory_ruling.judges_itself(path), path, expected=True)


@pytest.mark.parametrize(
    "path",
    [
        "src/claude/skills/github/SKILL.md",
        "tests/test_get_issue_context.py",
        "src/claude/lib/paths.py",
        "scripts/factory/loop_core.py",
        "tests/factory/test_prejudge.py",
        "docs/judge.md",
        "docs/json.md",
        ".github/workflows/ci.yml",
    ],
)
def test_the_judge_rules_on_other_paths(path: str) -> None:
    check_flag(factory_ruling.judges_itself(path), path, expected=False)


def _imports(folder: Path) -> set[str]:
    used: set[str] = set()
    for node in (n for p in folder.rglob("*.py") for n in ast.walk(ast.parse(p.read_bytes()))):
        if isinstance(node, ast.Import):
            used |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            used.add(node.module)
    return used


def test_no_new_file_can_stand_in_for_a_module_of_the_github_scripts() -> None:
    """These scripts look in ``lib`` first, and a module of the repository starts at its root.

    An installed package loads its own packages through the same folders.
    """
    used = _imports(Path(__file__).parents[2] / SCRIPTS)
    for name in ("markdown_it", "yaml"):
        check_in(name, {each.partition(".")[0] for each in used})
        spec = importlib.util.find_spec(name)
        for folder in (spec and spec.submodule_search_locations) or []:
            used |= _imports(Path(folder))
    for name in ("pr_context_helpers", "scripts.utils.path_validation", "mdurl"):
        check_in(name, used)
    paths = {
        f"{name.replace('.', '/')}.py"
        if name.startswith("scripts.")
        else f"src/claude/lib/{name.partition('.')[0]}.py"
        for name in used
    }
    check_equal({path for path in paths if not factory_ruling.judges_itself(path)}, set())
