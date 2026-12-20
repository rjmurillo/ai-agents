"""Find rows outside the slots that a frozen protocol owes.

The scorer keeps each distinct slot of the rows. A row with a rep above the registered
count, an unscored fixture, or an arm that its harness does not have would be a slot of
its own, and its tokens and acceptance would enter a track total. `slot_problems` names
such rows, and `wv_report` and `wv_replicate` refuse them before they score. The freeze
covers this module, because it decides which rows a report may score. The freeze does not
cover the two callers: they are report code, and `wv_freeze.UNFROZEN` lists them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .wv_report_gate import is_frozen
from .wv_score_runs import expected_slots, slot_of

if TYPE_CHECKING:
    from .wv_score_types import Slot
    from .wv_types import Doc

SLOT_FIELDS = ("harness", "arm", "fixture", "track", "rep")
SHOWN = 5


def _kind(slot: Slot, expected: list[Slot]) -> str:
    """Name the first field of a slot whose value no expected slot holds.

    Returns:
        The field name, or `combination` when each value is registered but not together.
    """
    for index, name in enumerate(SLOT_FIELDS):
        if all(slot[index] != want[index] for want in expected):
            return name
    return "combination"


def slot_problems(label: str, rows: list[Doc], cfg: Doc, tasks: Doc) -> list[str]:
    """Find rows outside the slots that a frozen protocol owes.

    Returns:
        One line per kind of row outside the expected slots, with the count and up to
        five slot names. Empty for a draft protocol.
    """
    if not is_frozen(cfg):
        return []
    expected = expected_slots(cfg, tasks)
    known = set(expected)
    kinds = {slot: _kind(slot, expected) for slot in sorted({slot_of(row) for row in rows} - known)}
    return [
        f"run {label!r}: {len(slots)} slots with a {kind} outside the registered slots, "
        f"for example {', '.join(str(slot) for slot in slots[:SHOWN])}"
        for kind in dict.fromkeys(kinds.values())
        for slots in [[slot for slot, held in kinds.items() if held == kind]]
    ]
