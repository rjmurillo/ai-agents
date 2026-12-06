"""Cost bound for extract_shas on a body with many distinct backtick widths.

The cost sits in the backtick rule of markdown-it-py, not in the script, so the meter counts the
steps run under that package and under the script folder together.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

import markdown_it
import pytest
from markdown_it import MarkdownIt
from markdown_it.rules_inline import backticks

from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable

_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1] / ".claude" / "skills" / "github" / "scripts" / "pr"
)
sys.path.insert(0, str(_SCRIPTS_DIR))

import check_review_thread_resolution_shas as _mod  # noqa: E402

_ROOTS = (Path(str(markdown_it.__file__)).parent, _SCRIPTS_DIR)
# Measured 2026-12-06 on the shipped parser (markdown-it-py 4.3.0), steps per character of body:
# 49.5, 41.0, 37.9 and 36.4 at 50, 100, 200 and 400 widths. With the closer cache ignored:
# 715, 1,409, 2,807 and 5,606, which doubles at each doubling. At the 40 and 80 widths used here:
# 51.3 then 42.7 as shipped (0.83 times), 576 then 1,130 with the cache ignored (1.96 times).
_WIDTHS = (40, 80)
_RATE_GROWTH = 1.5
_CACHE_GUARD = "if state.backticks.get(opener_length, -1) >= pos:"


def _body(widths: int) -> str:
    """A body whose backtick runs have the distinct widths 1 to ``widths - 1``."""
    return "x " + "".join("`" * width + " " for width in range(1, widths)) + "abc1234"


def _steps_per_character(extract_shas: Callable[[str], list[str]], widths: int) -> float:
    body = _body(widths)
    return steps_in(lambda: extract_shas(body), *_ROOTS) / len(body)


def _assert_flat_rate(extract_shas: Callable[[str], list[str]]) -> None:
    small, large = (_steps_per_character(extract_shas, widths) for widths in _WIDTHS)
    if small <= 0:
        pytest.fail("the meter counted no steps: it sees nothing")
    assert large <= _RATE_GROWTH * small, (
        f"{small:.1f} steps per character at {_WIDTHS[0]} widths, {large:.1f} at {_WIDTHS[1]}"
    )


def test_distinct_backtick_widths_stay_fast() -> None:
    assert _mod.extract_shas(_body(1700))[-1] == "abc1234"
    _assert_flat_rate(_mod.extract_shas)


def test_the_rate_bound_fails_when_the_closer_cache_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: the same check with the parser scanning for a closer every time.

    Every opener then rescans the runs after it, so the cost grows faster than the body does. The
    mutant gives the same answer as the shipped parser, so the check only sees its cost.
    """
    always_scan = mutant_of(backticks, "backtick", _CACHE_GUARD, "if True:")
    parser = MarkdownIt("commonmark").enable("table")
    parser.inline.ruler.at("backticks", always_scan)
    body = _body(_WIDTHS[1])
    shipped = _mod.extract_shas(body)
    monkeypatch.setattr(_mod, "_MARKDOWN", parser)
    if _mod.extract_shas(body) != shipped:
        pytest.fail("the mutant changes the answer, so it is not a cost only control")

    with pytest.raises(AssertionError, match="steps per character"):
        _assert_flat_rate(_mod.extract_shas)
