"""Attempt budget of a slot. Pure functions, no I/O.

The runner uses this rule to stop a slot. The scorer uses the same rule to say
that a slot is filled, so the coverage line and the runner cannot disagree.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .wv_types import Doc

# Causes that come from the machine, not from the arm. They have their own budget.
SETUP_FAILED = "setup failed"
NO_MODEL_OUTPUT = "no model output"
INFRA_PREFIXES = (SETUP_FAILED, NO_MODEL_OUTPUT)


def is_infra(void: str | None) -> bool:
    """Tell whether a void text names an infrastructure cause.

    Returns:
        True for a setup failure or an attempt with no model output.
    """
    return bool(void) and str(void).startswith(INFRA_PREFIXES)


def slot_finished(records: list[Doc], cfg: Doc) -> bool:
    """Tell whether a slot needs no more attempts.

    `records` are the attempts of one slot in attempt order. A slot is finished
    when its last attempt is scored, when it has `max_attempts` void attempts
    that are not infra attempts, or when it has `max_infra_attempts` infra
    attempts.

    Returns:
        True when the slot stops.
    """
    voids = [str(r["void"]) for r in records if r.get("void")]
    infra = sum(1 for text in voids if is_infra(text))
    return (
        bool(records and not records[-1].get("void"))
        or len(voids) - infra >= int(cfg["max_attempts"])
        or infra >= int(cfg["max_infra_attempts"])
    )
