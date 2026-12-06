"""Cost bound on `is_check_command` for a long run of command wrappers (REQ-048 AC-40, CWE-400).

Slicing the text once per wrapper copies it each time, so the cost is quadratic in the length.
The shipped loop advances an offset into one string and copies nothing.

The cost of the two regexes sits inside C calls. Neither a step count nor this memory bound sees a
backtracking regression there, and no clock bound covers that path.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.failure_classifier import classifier, is_check_command
from tests.growth_meter import peak_bytes
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable

# A step count does not tell the shipped loop from one that slices: both run once per wrapper,
# 3,270 then 6,520 steps for 250 then 500 wrappers as shipped, and 3,770 then 7,520 for the
# slicing mutant. The copies show in peak memory, which a loaded runner cannot change: 1,334
# bytes as shipped whatever the length (80,006 and 160,006 characters) once the check call before
# the measure has warmed the caches (a cold first call reads 1,590, and a warm one outside pytest
# 1,462), and 161,416 then
# 321,416 bytes with the loop slicing (2026-12-06). The old 2 s bound did not fail the mutant
# either: it took 1.749 s of CPU at 200,000 wrappers against 0.046 s as shipped.
_WRAPPER_RUN = "a=1 " * 20_000 + "pytest"
_COPY_LIMIT = len(_WRAPPER_RUN) // 2


def _assert_no_text_copies(is_check: Callable[[str], bool]) -> None:
    if not is_check(_WRAPPER_RUN):
        pytest.fail("the run ends in pytest, so it is a check command; this measures another path")

    def run() -> None:
        is_check(_WRAPPER_RUN)

    peak = peak_bytes(run)
    assert peak <= _COPY_LIMIT, (
        f"peak memory {peak} bytes for {len(_WRAPPER_RUN)} characters, limit {_COPY_LIMIT} bytes"
    )


def test_a_long_wrapper_run_is_a_check_and_copies_no_text() -> None:
    _assert_no_text_copies(is_check_command)


def test_the_copy_bound_fails_when_each_wrapper_is_sliced_off() -> None:
    """Negative control: the same check on the shipped module with the offset loop replaced.

    The mutant gives the same answer as the shipped function, so the check only sees its cost.
    """
    slicing = mutant_of(
        classifier,
        "is_check_command",
        "while (match := _CHECK_WRAPPER.match(text, pos)) is not None:\n"
        "        pos = match.end()\n"
        "    return _CHECK_HEAD.match(text, pos) is not None",
        "while (match := _CHECK_WRAPPER.match(text)) is not None:\n"
        "        text = text[match.end() :]\n"
        "    return _CHECK_HEAD.match(text) is not None",
    )

    short_run = "a=1 " * 50 + "pytest"
    if slicing(short_run) != is_check_command(short_run):
        pytest.fail("the mutant changes the answer, so it is not a cost only control")

    with pytest.raises(AssertionError, match="peak memory"):
        _assert_no_text_copies(slicing)
