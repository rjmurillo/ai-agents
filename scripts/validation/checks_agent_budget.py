"""Pre-PR wrapper for the agent description budget."""

from __future__ import annotations

from typing import TYPE_CHECKING

from checks_ci_parity import run_workflow_validator

if TYPE_CHECKING:
    from pathlib import Path


def validate_agent_description_budget(repo_root: Path) -> bool:
    return bool(
        run_workflow_validator(
            repo_root,
            "scripts/agent_description_budget.py",
            "--budget-file",
            "scripts/agent_description_budget.json",
        )
    )
