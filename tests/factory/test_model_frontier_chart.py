"""Every point of the frontier chart has a label that a reader can read."""

from __future__ import annotations

import pytest

from scripts.factory.model_frontier_chart import (
    LEFT,
    RIGHT,
    Point,
    Scale,
    draw,
    frontier_line,
    label_boxes,
    legend,
    marker,
    scale,
)
from tests.factory.model_frontier_helpers import WINDOWS
from tests.lib.expectations import expect, expect_equal, expect_in

POINT = Point(
    panel="current",
    name="Opus",
    detail="10 of 10 PRs, $1,000.00",
    low=1,
    high=1,
    rate=1,
    frontier=False,
    small_sample=True,
    doubt="small sample",
)


def test_labels_do_not_overlap_and_stay_on_the_page() -> None:
    names = [f"Model {n} / medium" for n in range(6)]
    costs = [0.02, 0.021, 5, 5, 60, 99]
    found = [
        POINT._replace(name=name, low=cost, high=cost)
        for name, cost in zip(names, costs, strict=True)
    ]
    boxes = list(label_boxes(found, scale(found)).values())
    expect_equal(len({box.top for box in boxes}), len(found))
    for box in boxes:
        expect(LEFT <= box.left < box.right <= RIGHT, f"{box} leaves the plot")


def test_a_long_label_near_the_middle_stays_on_the_page() -> None:
    long = POINT._replace(name="M" * 60, low=3, high=3)
    ends = [POINT._replace(low=1, high=1), POINT._replace(low=10, high=10)]
    box = label_boxes([long, *ends], Scale(0, 1))[long]
    expect(LEFT <= box.left < box.right <= RIGHT, f"{box} leaves the plot")


def test_the_frontier_line_never_goes_down_as_the_price_goes_up() -> None:
    best = POINT._replace(frontier=True, high=2, rate=0.8)
    dearer = best._replace(low=1, high=8, rate=0.7)
    better = best._replace(low=9, high=9, rate=0.9)
    lines = frontier_line([better, dearer, best], Scale(0, 1), lambda rate: rate * 100)
    heights = [line.split('y1="')[1].split('"')[0] for line in lines]
    expect_equal(heights, ["80.0", "80.0", "90.0", "80.0", "80.0"])


def test_the_chart_escapes_a_name() -> None:
    expect_in(
        "a&lt;b&gt;&amp;c: 10 of", draw([POINT._replace(name="a<b>&c", frontier=True)], WINDOWS)
    )


def test_the_legend_shows_each_marker_once_with_its_own_name() -> None:
    marks, names = legend(0)[::2], legend(0)[1::2]
    shapes = [mark.split(" fill=")[1] for mark in marks]
    for frontier, small_sample, name in (
        (True, False, "Frontier, large sample"),
        (True, True, "Frontier, small sample"),
        (False, False, "Dominated, large sample"),
        (False, True, "Dominated, small sample"),
    ):
        drawn = marker(POINT._replace(frontier=frontier, small_sample=small_sample), 0, 0)
        expect_in(f">{name}<", names[shapes.index(drawn.split(" fill=")[1])])
    expect_equal(len(set(shapes)), len(shapes))


def test_a_chart_with_no_point_is_an_error() -> None:
    with pytest.raises(ValueError, match="nothing to draw"):
        draw([], WINDOWS)
