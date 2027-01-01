"""The ``--ci-owner`` mode of ``pre_pr.py``: run the gates one CI job owns.

The pre-push hook skips every gate whose registry row names a CI job in
``ci_owned_by`` (ADR-135). The CI job calls ``pre_pr.py --ci-owner`` with its
own name, so the same rows select what it runs. A gate that names that job
cannot leave the hook without entering it.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pre_pr_sequence

from scripts.validation.evidence import EvidenceState, GatePolicy

if TYPE_CHECKING:
    import argparse


def registered_gates() -> tuple[pre_pr_sequence.Gate, ...]:
    """Read the registry.

    Returns:
        Every gate row, in run order.
    """
    return pre_pr_sequence._SEQUENCE


def known_owners() -> list[str]:
    """Collect the CI jobs that own a gate.

    Returns:
        Every job the registry names, sorted.
    """
    return sorted(
        {owner for gate in registered_gates() for owner in pre_pr_sequence.ci_owners(gate)}
    )


def add_ci_owner_argument(parser: argparse.ArgumentParser) -> None:
    """Add ``--ci-owner``. An owner no row names is a usage error (exit 2)."""
    parser.add_argument(
        "--ci-owner",
        default="",
        choices=known_owners(),
        metavar="'WORKFLOW JOB'",
        help=(
            "Run only the gates whose ci_owned_by names this CI job, and fail when one "
            f"is skipped. The CI job uses this. Example: '{pre_pr_sequence.CI_GATES_JOB}'"
        ),
    )


def owner_policy(ci_owner: str, base: GatePolicy) -> GatePolicy:
    """Make a skipped gate block an owner run.

    The hook may skip a gate because CI proves it. CI is the last place that
    runs it, so a skip here means nothing ran the check, and it must block.

    Returns:
        ``base`` without its SKIP exceptions, or ``base`` itself with no owner.
    """
    if not ci_owner:
        return base
    return GatePolicy(
        exceptions=tuple(
            replace(exception, states=states)
            for exception in base.exceptions
            if (states := exception.states - {EvidenceState.SKIP})
        )
    )
