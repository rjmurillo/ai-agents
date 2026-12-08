"""Cost and shape of the failure line rule in the plugin-cli-smoke.yml act payload allowance.

The rule in ``run_workflow_local_test.py`` ends a failure line at a bracketed Go duration. The
hostile input costs regex backtracking in one call, so one test keeps a clock and one pins the
duration class by its output, with a negative control that loosens the class.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest

from scripts.validation import run_workflow_local_test as w
from tests.lib.act_smoke_payload import _DECIDE, _EVENT, _FILTER_JOB, _decide_failure, _hint
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable


_MICRO = chr(92) + "u00b5"  # the backslash-u escape the pattern source spells for the micro sign
_BRACKET_START = r"Failure - Main (?P<step>.+?) \["
_BRACKET_END = r"\][ \t]*$"


def _assert_a_bracket_that_is_no_duration_does_not_end_the_failure_line(
    hint: Callable[[str], str | None],
) -> None:
    text = _decide_failure().replace("[130.202547ms]", "[soon]")
    assert hint(text) is None, "the failure line accepted a bracket that is not a duration"


# The duration class `[0-9.]+ ... unit` stops the backtracking. With it loosened to `[^\]]*`, the
# hostile input ran past a 6 s alarm against 0.0128 s of CPU shipped (2026-12-06), and `[soon]`
# ended the failure line, so this pins the class by its output.
def test_a_bracket_that_is_no_duration_does_not_end_the_failure_line() -> None:
    _assert_a_bracket_that_is_no_duration_does_not_end_the_failure_line(_hint)


# Clock kept: no count sees the cost (762 steps at 1,000 and at 100,000 brackets), which sits in
# one regex call. Shipped takes 0.0128 s of CPU, so the 2 s bound leaves 150 times headroom. A
# loaded runner can fail this with correct code.
def test_a_long_adversarial_failure_line_is_rejected_quickly() -> None:
    hostile = f"      {_FILTER_JOB}   \u274c  Failure - Main {_DECIDE}" + " [" * 100_000 + "\n"
    started = time.process_time()
    hint = _hint(_decide_failure() + hostile)
    cpu = time.process_time() - started

    if hint is not None:
        pytest.fail(f"the hostile line gave the hint {hint!r}")
    assert cpu < 2.0, f"the failure line scan took {cpu:.3f}s of CPU, bound 2 s"


def test_the_bracket_check_fails_when_the_duration_class_is_loosened() -> None:
    """Negative control: the same check on the shipped module with the class widened."""
    duration = f"(?:[0-9.]+(?:ns|us|{_MICRO}s|ms|s|m|h))+"
    old = _BRACKET_START + duration + _BRACKET_END
    loosened = mutant_of(
        w, "_act_limitation_hint", f'r"{old}"', f'r"{_BRACKET_START}[^\\]]*{_BRACKET_END}"'
    )

    with pytest.raises(AssertionError, match="not a duration"):
        _assert_a_bracket_that_is_no_duration_does_not_end_the_failure_line(
            lambda text: loosened(text, _EVENT)
        )
