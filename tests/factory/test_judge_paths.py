"""Which paths the factory judge may not rule on, by the name of the path."""

from __future__ import annotations

import pytest

from scripts.factory import factory_ruling
from tests.factory.factory_helpers import check_flag


@pytest.mark.parametrize(
    "path",
    [
        "scripts/factory/judge_cases.py",
        "scripts/factory/inner/judge_runs.py",
        "tests/factory/inner/test_judge_runs.py",
        ".project-toolkit/factory/improvement-loop/proof/judge/README.md",
        # An entry here lets a red check pass in the judge's first step.
        ".project-toolkit/pr-checks/dispositions.json",
        ".project-toolkit/pr-checks/new.json",
        # The judge may run each script that reads, so the whole folder is June's.
        "src/claude/skills/github/scripts/pr/close_pr.py",
    ],
)
def test_the_judge_does_not_rule_on_its_own_exam(path: str) -> None:
    check_flag(factory_ruling.judges_itself(path), path, expected=True)


@pytest.mark.parametrize(
    "path",
    [
        "src/claude/skills/github/SKILL.md",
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
