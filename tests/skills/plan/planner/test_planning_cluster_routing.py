"""The merged planning cluster must redirect to skills that exist.

Issue #5945: execution-plans sent milestone work to planner, though plan owned
it, and autoplan never routed to planner at all. ADR-131 Amendment 2026-12-08
folded planner, requirements-interview, and execution-plans into plan. These
checks protect the merged state: autoplan routes plan-file execution to plan,
no routing row or description sends work to a retired skill, and every
redirect in the cluster names a skill that exists. Every check runs on each
rendered copy, so a template or mirror regression fails here. The plan
trigger and description checks live in test_plan_planner_trigger_ownership.py.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]

CLUSTER = ("plan", "spec")
COPY_ROOTS = (".claude/skills", "src/claude/skills", "src/copilot-cli/skills")
RETIRED_SKILLS = ("planner", "requirements-interview", "execution-plans")
# A redirect is `(use X)` after "Do NOT use", or `(X)` after "Not" in the short form.
REDIRECT_START_RE = re.compile(r"Do NOT use|\bNot ")
USE_TARGET_RE = re.compile(r"\((?:use )?([a-z0-9-]+)\)")


def _copies(name: str) -> list[str]:
    """Return every committed copy of one skill: template plus mirrors."""
    return [f"templates/skills/{name}.SKILL.md.tmpl"] + [
        f"{root}/{name}/SKILL.md" for root in COPY_ROOTS
    ]


def _redirects(relative_path: str) -> str:
    """Return the redirect part of a skill's description, or an empty string."""
    text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
    description = yaml.safe_load(text.split("---", 2)[1])["description"]
    parts = REDIRECT_START_RE.split(description, maxsplit=1)
    return parts[1] if len(parts) == 2 else ""


@pytest.mark.parametrize("path", _copies("autoplan"))
def test_autoplan_routes_plan_file_execution_to_plan(path: str) -> None:
    """AC6: the routing table sends approved-plan execution to plan, not planner."""
    text = (REPO_ROOT / path).read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| ")]

    assert any("Skill: plan," in row and "plan file" in row for row in rows), path
    for retired in RETIRED_SKILLS:
        assert not any(f"Skill: {retired}" in row for row in rows), f"{path} routes to {retired}"


@pytest.mark.parametrize("name", CLUSTER)
def test_every_cluster_redirect_names_a_real_skill(name: str) -> None:
    """AC8: every redirect in the cluster names a skill directory that exists."""
    for path in _copies(name):
        targets = USE_TARGET_RE.findall(_redirects(path))
        assert targets, f"{path} has no redirect"
        missing = [t for t in targets if not (REPO_ROOT / ".claude/skills" / t).is_dir()]
        assert not missing, f"{path} redirects to missing skills {missing}"


@pytest.mark.parametrize("name", CLUSTER)
def test_no_cluster_redirect_names_a_retired_skill(name: str) -> None:
    """The fold removed planner, requirements-interview, and execution-plans."""
    for path in _copies(name):
        targets = set(USE_TARGET_RE.findall(_redirects(path)))
        retired = targets & set(RETIRED_SKILLS)
        assert not retired, f"{path} redirects to retired skills {sorted(retired)}"
