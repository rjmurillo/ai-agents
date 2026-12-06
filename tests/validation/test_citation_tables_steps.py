"""Step growth for the citation table scanner: a count, so a loaded runner cannot fail it."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from scripts.validation import citation_tables
from tests.step_meter import steps_in

_SCANNER_DIR = Path(citation_tables.__file__).parent
_SMALL_ITEMS = 250
_LARGE_ITEMS = 500
# Twice the items is twice the steps when every line costs the same, and more when a line walks
# the items open above it. Measured on 250 and 500 nested items: 2.0 times as shipped, 2.9 times
# with the open-item count taken by a walk, 3.9 times with every line classified from the top.
# This replaces the clocked copy of this test (1,500 nested items, under one second). That clock
# passed the walk mutant (0.09 s) and failed only a loop that reclassifies every line (15.6 s),
# which the step bound also fails. No regex mutant tried slowed these inputs, because the break
# marker patterns are not reached by them.
_LINEAR_GROWTH = 2.2
_OPEN_ITEM_COUNT = "return bisect_right(self._items, indent, key=lambda item: item.offset)"
_OPEN_ITEM_WALK = "return sum(1 for item in self._items if item.offset <= indent)"


def _item_steps(count: int, *roots: Path) -> int:
    """Count the scanner steps to classify ``count`` items, each nested one level deeper.

    Returns:
        The bytecode instructions run under ``roots`` while the last line is read.
    """
    lines = [f"{' ' * (2 * depth)}- item {depth}" for depth in range(count)]
    lines += ["| a |", "|---|", "| x |"]
    found: list[bool] = []
    steps = steps_in(lambda: found.append(citation_tables.table_row(lines, len(lines) - 1)), *roots)
    if found != [False]:  # the table lines are lazy text of the last item, so no row
        pytest.fail(f"expected no table row after {count} nested items, got {found}")
    if steps < count:
        pytest.fail(f"the meter counted {steps} steps for {count} items: it saw nothing")
    return steps


def _assert_item_steps_linear(*roots: Path) -> None:
    small, large = (_item_steps(count, *roots) for count in (_SMALL_ITEMS, _LARGE_ITEMS))
    if large > _LINEAR_GROWTH * small:
        pytest.fail(
            f"classifying nested list items is not linear: {small} steps for {_SMALL_ITEMS}, "
            f"{large} steps for {_LARGE_ITEMS}, over the {_LINEAR_GROWTH} times bound"
        )


def test_many_list_items_are_classified_in_linear_time() -> None:
    """Twice the nested items cost twice the steps, so no line walks the items open above it."""
    _assert_item_steps_linear(_SCANNER_DIR)


def test_the_step_bound_fails_when_each_line_walks_the_open_items(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the scanner with its open-item count taken by a walk must fail."""
    source = Path(citation_tables.__file__).read_text(encoding="utf-8")
    if source.count(_OPEN_ITEM_COUNT) != 1:
        pytest.fail("the open-item count moved: point this control at it again")
    # The mutant is this repository's own module with that one expression changed.
    mutant_file = tmp_path / "citation_tables_walk.py"
    mutant_file.write_text(source.replace(_OPEN_ITEM_COUNT, _OPEN_ITEM_WALK), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("citation_tables_walk", mutant_file)
    if spec is None or spec.loader is None:
        pytest.fail("the mutant module could not be loaded")
    mutant = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mutant)
    monkeypatch.setattr(citation_tables, "_Scanner", vars(mutant)["_Scanner"])

    with pytest.raises(pytest.fail.Exception, match="not linear"):
        _assert_item_steps_linear(_SCANNER_DIR, tmp_path)
