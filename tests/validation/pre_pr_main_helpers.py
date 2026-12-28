"""Shared stubs for the pre_pr main entry point tests.

Used by test_pre_pr_main.py, test_pre_pr_banner_shown.py, and
test_pre_pr_banner_suppressed.py. Those files were split from
tests/test_validation_pre_pr.py (issue #6211) so that xdist ``loadfile``
workers stay balanced; the stubs live here so the three files share one copy.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from scripts.validation.pre_pr import run_all_validations

if TYPE_CHECKING:
    from scripts.validation.pre_pr_sequence import _Gate


def sequence_with_passing_gates(failing: str = "") -> tuple[_Gate, ...]:
    """Every gate in ``_SEQUENCE`` as a passing stub, except ``failing``, which fails.

    The runner tests check the runner, not the gates. A gate that runs for real
    reads the working tree, so one content defect would fail tests that do not
    test that content (issue #7859). ``Generated Artifact Staleness`` also
    rewrites generated files while sibling xdist workers read them (issue #5502).
    ``test_pre_pr_covers_workflow_validators.py`` runs each real gate with its
    subprocesses faked and fails when one raises.

    Returns:
        The stubbed gates, in sequence order.
    """
    # pre_pr loads pre_pr_sequence as a flat module for direct script execution.
    # Read through the function so the patch targets that exact module identity.
    sequence = run_all_validations.__globals__["_SEQUENCE"]
    return tuple(
        replace(gate, run=lambda _repo_root, _args, passes=gate.name != failing: passes)
        for gate in sequence
    )


def sequence_with_failing_python_syntax() -> tuple[_Gate, ...]:
    return sequence_with_passing_gates(failing="Python Syntax (compile gate)")
