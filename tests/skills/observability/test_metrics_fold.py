"""Contract tests for the metrics fold into observability.

The `metrics` skill folded into `observability` (ADR-131, Amendment
2026-12-08). The procedure now lives in `references/metrics.md` and the six
scripts in `scripts/`. These tests pin what a later edit can break without
another gate noticing: the moved procedure and scripts, the body pointer, the
description trigger, the retired skill trees, and the repointed callers.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from tests.require_support import require
from tests.skills.fold_contract_support import read_text

# Any value a test checks.
_Value = Any


def _verify(condition: _Value, message: str = "requirement failed") -> None:
    """Fail the test with message unless condition is truthy.

    Args:
        condition: The value that must be truthy.
        message: The failure text.
    """
    require(condition, message)


_ROOT = Path(__file__).resolve().parents[3]
_PARENT = _ROOT / "src" / "claude" / "skills" / "observability"
_PROCEDURE = _PARENT / "references" / "metrics.md"
_TEMPLATE = _ROOT / "templates" / "skills" / "observability.SKILL.md.tmpl"
_DESCRIPTION = (
    "Query agent JSONL event logs and collect agent usage metrics from git history. "
    "Use for `query agent logs`, `find slow tool calls`, `show agent errors`, "
    "`what to log`, or `collect agent metrics`."
)
_SCRIPTS = (
    "collect_metrics.py",
    "backlog_provenance.py",
    "backlog_provenance_report.py",
    "defect_lineage.py",
    "defect_lineage_record.py",
    "defect_lineage_report.py",
)
_RENDERED_ROOTS = [
    _ROOT / ".claude" / "skills",
    _ROOT / "src" / "claude" / "skills",
    _ROOT / "src" / "codex" / "skills",
    _ROOT / "src" / "copilot-cli" / "skills",
    _ROOT / "src" / "cursor" / "skills",
    _ROOT / "src" / "muse" / "skills",
    _ROOT / "src" / "hermes" / "project-toolkit-quality" / "skills",
]
_RETIRED_ROOTS = [*_RENDERED_ROOTS, _ROOT / ".agents" / "skills"]
_CALLERS = (
    "docs/skills/README.md",
    "docs/skills/observability.md",
    "templates/skills/observability.SKILL.md.tmpl",
    "templates/skills/ai-agents-diagnostics-toolkit.SKILL.md.tmpl",
)
_COLLECT_CALLERS = (
    "scripts/ci/check_metrics_thresholds.py",
    "scripts/ci/collect_metrics_and_report.py",
)


def test_the_retired_skill_leaves_no_tree_behind() -> None:
    _verify(not (_ROOT / "templates" / "skills" / "metrics.SKILL.md.tmpl").exists())
    _verify(not (_ROOT / "docs" / "skills" / "metrics.md").exists())
    _verify(not (_ROOT / "tests" / "skills" / "metrics").exists())


@pytest.mark.parametrize("root", _RETIRED_ROOTS, ids=lambda root: str(root.relative_to(_ROOT)))
def test_no_rendered_root_carries_the_retired_skill(root: Path) -> None:
    retired = root / "metrics"
    _verify(not os.path.lexists(retired), f"{retired} still exists, or is a dangling link")


@pytest.mark.parametrize("root", _RENDERED_ROOTS[1:], ids=lambda root: str(root.relative_to(_ROOT)))
def test_each_mirror_carries_the_moved_procedure_and_scripts(root: Path) -> None:
    parent = root / "observability"
    _verify((parent / "references" / "metrics.md").is_file(), f"{parent} lacks the procedure")
    for script in _SCRIPTS:
        _verify((parent / "scripts" / script).is_file(), f"{parent} lacks scripts/{script}")


def test_the_description_names_the_metrics_trigger() -> None:
    _verify(f"\ndescription: {_DESCRIPTION}\n" in read_text(_TEMPLATE))


def test_the_body_points_at_the_procedure() -> None:
    body = read_text(_TEMPLATE)
    pointer = body[body.index("**Agent usage metrics.**") :][:500]
    _verify("references/metrics.md" in pointer)
    _verify("collect_metrics.py" in pointer)


def test_the_trigger_table_routes_metrics_requests() -> None:
    triggers = read_text(_TEMPLATE).split("## Triggers\n", 1)[1].split("\n## ", 1)[0]
    _verify("| `collect agent metrics` |" in triggers)


def test_the_parent_is_user_facing() -> None:
    _verify("user-facing: true" in read_text(_TEMPLATE))


def test_the_procedure_keeps_the_metrics_behavior() -> None:
    text = read_text(_PROCEDURE)
    for needle in (
        "## Metrics Collected",
        "## Backlog Provenance",
        "## Defect Lineage",
        "## Detection Patterns",
        "## Output Formats",
        "Exit codes: 0 ok, 1 invalid record, 2 bad path, JSON, or argument, 3 git cannot run",
        "<!-- vendor-portability: declared.",
    ):
        _verify(needle in text, f"{needle} missing from the moved procedure")


def test_the_procedure_runs_scripts_from_the_new_location() -> None:
    text = read_text(_PROCEDURE)
    _verify("skills/metrics/" not in text)
    _verify("skills/observability/scripts/collect_metrics.py" in text)


@pytest.mark.parametrize("path", _CALLERS)
def test_callers_name_no_retired_skill(path: str) -> None:
    text = read_text(_ROOT / path)
    _verify("](metrics.md)" not in text)
    _verify("`metrics` skill" not in text)
    _verify("skills/metrics/" not in text)


@pytest.mark.parametrize("path", _COLLECT_CALLERS)
def test_ci_callers_run_the_moved_collector(path: str) -> None:
    text = read_text(_ROOT / path)
    _verify(".claude/skills/observability/scripts/collect_metrics.py" in text)
    _verify(".claude/skills/metrics/" not in text)
