"""Cost bound for the compliance list scan in check_rule_adr_citations.py.

A spy on the item regex counts the scans one long ADR list makes, so a cap or a tail window that
goes away shows as work, and a negative control rebuilds the module without each bound.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    import re
    from collections.abc import Callable

_VALIDATION = Path(__file__).resolve().parents[2] / "scripts" / "validation"
if str(_VALIDATION) not in sys.path:
    sys.path.insert(0, str(_VALIDATION))

import check_rule_adr_citations as gate

from tests.step_mutants import mutant_of

# The budget is two literals, not read from the module: a test built from `_COMPLY_LIST_MAX`
# would move with the constant and pass when someone raises it. Measured on 3,000 items
# (2026-12-06): shipped 64 item scans over 4,096 characters; the cap raised to 1,000 made 1,000
# scans over 64,000; the tail window removed made 64 scans over 1,710,944. A step count sees the
# cap (1,369 shipped, 5,312 and 10,562 at 250 and 500 items raised) but not the window (1,049 at
# every size), because each scan is one regex call, so a spy on the scans covers both. The old
# 200 rep clock took 0.175 s CPU shipped and 0.65 s with the cap raised, so its 5 s bound passed
# that mutant and failed only the window one, which ran past an 8 s alarm. Shipped sits exactly on
# both limits on purpose: any change to the cap or the window must move them in this file too.
_LONG_LIST_ITEMS = 3_000
_ITEM_SCAN_BUDGET = 64
_SCANNED_CHAR_BUDGET = 64 * 64


def _scan_work(complies: Callable[[str], bool], monkeypatch: pytest.MonkeyPatch) -> tuple[int, int]:
    """Run ``complies`` on a long list and count the item scans it makes.

    The spy goes into the function's own globals, not onto the module, so a rebuilt copy from
    ``mutant_of`` (which has globals of its own) is counted the same way as the shipped one.

    Returns:
        The number of item scans and the number of characters those scans cover.
    """
    scope = complies.__globals__
    real = scope["_COMPLY_LIST_ITEM_RE"]
    widths: list[int] = []

    class _ItemScanSpy:
        @staticmethod
        def search(string: str, pos: int = 0, endpos: int = sys.maxsize) -> re.Match[str] | None:
            widths.append(min(endpos, len(string)) - pos)
            return real.search(string, pos, endpos)

    monkeypatch.setitem(scope, "_COMPLY_LIST_ITEM_RE", _ItemScanSpy())
    before = "Pin changes pass " + ", ".join(["ADR-042"] * _LONG_LIST_ITEMS) + ", "
    if complies(before):
        pytest.fail("a list of ADR items with no later mention is not compliance")
    return len(widths), sum(widths)


def _assert_bounded_scan_work(
    complies: Callable[[str], bool], monkeypatch: pytest.MonkeyPatch
) -> None:
    scans, chars = _scan_work(complies, monkeypatch)
    if scans < 1:
        pytest.fail("the spy saw no item scan, so it measures nothing")
    assert scans <= _ITEM_SCAN_BUDGET, f"{scans} item scans, limit {_ITEM_SCAN_BUDGET}"
    assert chars <= _SCANNED_CHAR_BUDGET, (
        f"{scans} item scans over {chars} characters, limit {_SCANNED_CHAR_BUDGET}"
    )


def test_a_very_long_adr_list_costs_bounded_work_per_mention(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 3,000 item list ran unbounded passes per mention before the cap."""
    _assert_bounded_scan_work(gate._complies, monkeypatch)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("_COMPLY_LIST_MAX = 64", "_COMPLY_LIST_MAX = 1000"),
        ("max(0, end - _COMPLY_LIST_WINDOW)", "0"),
    ],
    ids=["item cap raised", "tail window removed"],
)
def test_the_scan_budget_fails_when_the_cap_or_the_window_is_gone(
    old: str, new: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check on the shipped module with one bound removed.

    Each mutant gives the same answer as the shipped function, so the check only sees its cost.
    """
    slower = mutant_of(gate, "_complies", old, new)

    with pytest.raises(AssertionError, match="item scans"):
        _assert_bounded_scan_work(slower, monkeypatch)
