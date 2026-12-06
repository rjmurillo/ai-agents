"""Cost bound for extract_shas on a body with many distinct backtick widths.

The cost sits in the backtick rule of markdown-it-py, not in the script, so the meter counts the
steps run under that package and under the script folder together.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import markdown_it
import pytest
from markdown_it import MarkdownIt
from markdown_it.rules_inline import backticks

from tests.growth_meter import assert_growth
from tests.step_meter import steps_in
from tests.step_mutants import mutant_of

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1] / ".claude" / "skills" / "github" / "scripts" / "pr"
)


def _load_script() -> ModuleType:
    """Load the script from its file and put ``sys.path`` back as it was.

    The script adds up to three folders to ``sys.path`` while it imports. Its own imports stay
    bound after the restore, and the extract call needs no others. The restore covers
    ``sys.path`` only: the helper modules the script imports stay in ``sys.modules``.

    Returns:
        The script module, held by this file only (it is not put into ``sys.modules``).
    """
    name = "check_review_thread_resolution_shas"
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS_DIR / f"{name}.py")
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {name}")
    module = importlib.util.module_from_spec(spec)
    saved_path = list(sys.path)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved_path
    return module


_mod = _load_script()

_ROOTS = (Path(str(markdown_it.__file__)).parent, _SCRIPTS_DIR)
# Measured 2026-12-06 on the shipped parser (markdown-it-py 4.3.0), steps per character of body:
# 49.5, 41.0, 37.9 and 36.4 at 50, 100, 200 and 400 widths. With the closer cache ignored:
# 715, 1,409, 2,807 and 5,606, which doubles at each doubling. At the 40 and 80 widths used here:
# 54.0 then 42.7 as shipped (0.79 times), 579 then 1,130 with the cache ignored (1.95 times).
_WIDTHS = (40, 80)
_RATE_GROWTH = 1.5
# The line sits in markdown-it-py 4.3.0 (pyproject.toml allows 4.2.0 and up). A release that moves
# it makes mutant_of fail and name the string, so point this constant at the new line.
_CACHE_GUARD = "if state.backticks.get(opener_length, -1) >= pos:"


def _body(widths: int) -> str:
    """Build a body whose backtick runs have the distinct widths 1 to ``widths - 1``.

    Returns:
        The body text, ending in one short SHA.
    """
    return "x " + "".join("`" * width + " " for width in range(1, widths)) + "abc1234"


def _steps_per_character(extract_shas: Callable[[str], list[str]], widths: int) -> float:
    body = _body(widths)
    return steps_in(lambda: extract_shas(body), *_ROOTS) / len(body)


def _assert_flat_rate(extract_shas: Callable[[str], list[str]]) -> None:
    small, large = (_steps_per_character(extract_shas, widths) for widths in _WIDTHS)
    assert_growth(small, large, _RATE_GROWTH, f"steps per character at {_WIDTHS} widths")


def test_distinct_backtick_widths_stay_fast() -> None:
    _assert_flat_rate(_mod.extract_shas)  # first: a regression fails here and names its cause

    assert _mod.extract_shas(_body(1700))[-1] == "abc1234"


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
