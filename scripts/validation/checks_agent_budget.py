"""Pre-PR wrapper for the agent description budget."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from checks_ci_parity import _run_workflow_validator  # noqa: E402


def validate_agent_description_budget(repo_root: Path) -> bool:
    """Fail when an agent description passes its cap or the total passes its ceiling.

    ``tests/test_agent_description_budget.py`` asserts the same budget file in
    CI (``pytest.yml``); running it here catches a regrown description before push.
    """
    return bool(
        _run_workflow_validator(
            repo_root,
            "scripts/agent_description_budget.py",
            "--budget-file",
            "scripts/agent_description_budget.json",
        )
    )
