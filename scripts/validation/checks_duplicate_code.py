"""Pre-PR wrapper for the Python duplicate-code gate."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _SCRIPT_DIR.parent.parent
for _path in (_SCRIPT_DIR, _PROJECT_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import check_duplicate_code  # noqa: E402
from checks_ci_parity import require_base_ref, run_workflow_validator  # noqa: E402

from scripts.validation.evidence import REASON_TOOL_ABSENT, CheckOutcome  # noqa: E402

_CHECKER = "scripts/validation/check_duplicate_code.py"


def validate_duplicate_code(repo_root: Path) -> bool | CheckOutcome:
    """Reject new Python copy/paste blocks using the workflow's baseline ceiling.

    Without the locked jscpd runner the gate measured nothing, so it is
    ``BLOCKED``, not a ``FAIL`` that reads as a new clone (issue #7811). Both
    stop the push. The check runs before the base ref is refreshed.
    """
    if (repo_root / _CHECKER).exists():
        try:
            check_duplicate_code.resolve_runner(repo_root)
        except check_duplicate_code.GateError as exc:
            return CheckOutcome.blocked(
                "Python Duplicate Code Detection",
                reason=REASON_TOOL_ABSENT,
                scope="python tree",
                detail=str(exc),
            )
    base_ref = require_base_ref(repo_root, "Python duplication")
    return bool(run_workflow_validator(repo_root, _CHECKER, "--base-ref", base_ref))
