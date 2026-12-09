"""The plan skill owns every planning request, with no split ownership left.

Issue #5945 split plan and planner, then pinned which one owned each trigger.
ADR-131 Amendment 2026-12-08 folded planner, requirements-interview, and
execution-plans into plan, so the split no longer exists. These checks protect
the merged state: the plan description names no retired skill, the plan page
routes plan-file work to references/planner.md, and the resume triggers still
make the executor reconcile finished work. Every check runs on each rendered
copy, so a template or mirror regression fails here.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]

COPY_ROOTS = (
    ".agents/skills",
    ".claude/skills",
    "src/claude/skills",
    "src/codex/skills",
    "src/copilot-cli/skills",
    "src/cursor/skills",
    "src/muse/skills",
)
PLAN_COPIES = ["templates/skills/plan.SKILL.md.tmpl"] + [
    f"{root}/plan/SKILL.md" for root in COPY_ROOTS
]
RETIRED_SKILLS = ("planner", "requirements-interview", "execution-plans")
RETIRED_SKILL_RE = re.compile(r"(?<![\w/-])(" + "|".join(RETIRED_SKILLS) + r")(?![\w-])")
RETIRED_PLANNER_TRIGGERS = ("plan this feature", "create implementation plan")
PLANNER_REFERENCE = REPO_ROOT / "src/claude/skills/plan/references/planner.md"
EXECUTOR = REPO_ROOT / "src/claude/skills/plan/scripts/planner/executor.py"


def _read(relative_path: str) -> tuple[str, str]:
    """Return a skill file's text and its frontmatter ``description``."""
    text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
    return text, yaml.safe_load(text.split("---", 2)[1])["description"]


@pytest.mark.parametrize("path", PLAN_COPIES)
def test_plan_description_names_no_retired_skill(path: str) -> None:
    """The plan description must not point at a skill that no longer exists."""
    description = _read(path)[1]

    assert not RETIRED_SKILL_RE.search(description), f"{path}: {description}"


@pytest.mark.parametrize("path", PLAN_COPIES)
def test_plan_does_not_claim_retired_planner_triggers(path: str) -> None:
    """Generic plan-authoring phrases stay out of the plan description."""
    description = _read(path)[1].lower()

    for trigger in RETIRED_PLANNER_TRIGGERS:
        assert trigger not in description, f"{path} claims {trigger!r}"


@pytest.mark.parametrize("path", PLAN_COPIES)
def test_plan_routes_plan_file_execution_to_the_planner_reference(path: str) -> None:
    """A request to execute, review, or resume a plan file loads references/planner.md."""
    text = _read(path)[0]
    rows = [line for line in text.splitlines() if line.startswith("| ")]

    assert any("plan file" in row and "references/planner.md" in row for row in rows), path


@pytest.mark.parametrize("trigger", ["resume execution", "pick up where the plan left off"])
def test_resume_triggers_make_the_executor_reconcile(trigger: str) -> None:
    """A resume trigger must make executor.py check work already done first.

    Without reconciliation, step 1 starts milestone execution and can run
    completed milestones again (PR #5965 review).
    """
    spec = importlib.util.spec_from_file_location("planner_executor", EXECUTOR)
    assert spec is not None and spec.loader is not None
    executor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(executor)

    assert f"`{trigger}`" in PLANNER_REFERENCE.read_text(encoding="utf-8"), trigger
    assert executor.detect_reconciliation_signals(trigger), trigger
    assert not executor.detect_reconciliation_signals("pick up the next plan item")
