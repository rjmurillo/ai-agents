"""Draw the model frontier as an SVG file that GitHub shows in light and dark themes.

Color says if a point is on the frontier. Fill says if its sample is large enough. Every point
has a text label, so no reader needs the color.
"""

from __future__ import annotations

import math
from html import escape
from itertools import accumulate, pairwise
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.dispatch_rules import InputError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    Spot = tuple[float, float]

WIDTH = 880
LEFT, RIGHT = 64, 856
HEADER = 104
PANEL_TITLE = 34
ROW = 19
PLOT = 150
PANEL_FOOT = 62
# The label font is 12 px. This is a wide estimate, so a label seldom needs more room.
CHAR = 6.9
SURFACE, INK, MUTED = "#ffffff", "#191919", "#666666"
GRID, ACCENT, GREY = "#e4e4e4", "#257de0", "#767676"


class Point(NamedTuple):
    """One model and thinking level on the chart."""

    panel: str
    name: str
    detail: str
    low: float
    high: float
    rate: float
    frontier: bool
    small_sample: bool
    doubt: str


class Box(NamedTuple):
    """The place of one label."""

    left: float
    top: float
    right: float
    bottom: float


class Scale(NamedTuple):
    """A log axis over whole powers of ten."""

    first: int
    last: int

    def x(self, value: float) -> float:
        """Place a price.

        Returns:
            The horizontal position.
        """
        share = (math.log10(value) - self.first) / (self.last - self.first)
        return LEFT + share * (RIGHT - LEFT)


def text(x: float, y: float, words: str, **style: str) -> str:
    """Write one line of text.

    Returns:
        The SVG element.
    """
    extra = "".join(f' {name.replace("_", "-")}="{value}"' for name, value in style.items())
    return f'<text x="{x:.1f}" y="{y:.1f}"{extra}>{escape(words)}</text>'


def line(start: Spot, end: Spot, color: str, width: float = 1) -> str:
    """Draw one line.

    Returns:
        The SVG element.
    """
    (x1, y1), (x2, y2) = start, end
    ends = f'x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"'
    return f'<line {ends} stroke="{color}" stroke-width="{width}"/>'


def scale(points: list[Point]) -> Scale:
    """Fit an axis around every price range.

    Returns:
        The axis.
    """
    first = math.floor(math.log10(min(p.low for p in points)))
    return Scale(first, max(first + 1, math.ceil(math.log10(max(p.high for p in points)))))


def words(point: Point) -> str:
    """Write the label of a point.

    Returns:
        The label text.
    """
    doubt = "provisional" if point.small_sample else point.doubt
    return f"{point.name}: {point.detail}" + (f" ({doubt})" if doubt else "")


def label_boxes(points: list[Point], axis: Scale) -> dict[Point, Box]:
    """Place one label per row above the plot, so no label crosses another.

    Labels in the left half run to the right, and labels in the right half run to the left. A label
    that would leave the plot moves back into it.

    Returns:
        The box of each label. The top of the first row is 0.
    """
    boxes = {}
    ordered = sorted(points, key=lambda p: (axis.x(p.high), p.rate, p.name))
    middle = (LEFT + RIGHT) / 2
    left = [p for p in ordered if axis.x(p.high) < middle]
    right = [p for p in ordered if axis.x(p.high) >= middle]
    rows = [*left, *reversed(right)]
    for row, point in enumerate(rows):
        x, width = axis.x(point.high), len(words(point)) * CHAR
        start = max(LEFT, min(x if point in left else x - width, RIGHT - width))
        boxes[point] = Box(start, row * ROW, start + width, (row + 1) * ROW)
    return boxes


def marker(point: Point, x: float, y: float) -> str:
    """Draw a point: blue on the frontier, hollow for a small sample.

    Returns:
        The SVG element.
    """
    color = ACCENT if point.frontier else GREY
    fill = SURFACE if point.small_sample else color
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{fill}" stroke="{color}" '
        f'stroke-width="2.5"/>'
    )


def frontier_line(points: list[Point], axis: Scale, y: Callable[[float], float]) -> list[str]:
    """Draw the best rate that each price has reached.

    Returns:
        The SVG elements.
    """
    best = sorted((p for p in points if p.frontier), key=lambda p: (p.high, -p.rate))
    # An overlap of price ranges can put a dearer pair with a lower rate on the frontier too.
    reached = accumulate((p.rate for p in best), max)
    spots = [(axis.x(p.high), y(rate)) for p, rate in zip(best, reached, strict=True)]
    ends = [*spots[1:], (RIGHT, 0)]
    flat = [line((x, h), (end, h), ACCENT, 2) for (x, h), (end, _) in zip(spots, ends, strict=True)]
    steps = [line((x, before), (x, h), ACCENT, 2) for (_, before), (x, h) in pairwise(spots)]
    return [*flat, *steps]


def grid(axis: Scale, floor: int, bottom: float, y: Callable[[float], float]) -> list[str]:
    """Draw the two axes with their names.

    Returns:
        The SVG elements.
    """
    small = {"fill": MUTED, "font_size": "11"}
    out = [line((LEFT, bottom), (RIGHT, bottom), GREY)]
    for percent in range(floor, 101, 10):
        height = y(percent / 100)
        out += [
            line((LEFT, height), (RIGHT, height), GRID),
            text(LEFT - 8, height + 4, f"{percent}%", text_anchor="end", **small),
        ]
    for power in range(axis.first, axis.last + 1):
        x = axis.x(10**power)
        out += [
            line((x, bottom), (x, bottom + 5), GREY),
            text(x, bottom + 18, f"${10**power:g}", text_anchor="middle", **small),
        ]
    name = "List-price USD per merged PR, log scale (left is better)"
    middle = (LEFT + RIGHT) / 2
    return [*out, text(middle, bottom + 38, name, text_anchor="middle", fill=MUTED)]


def panel(title: str, points: list[Point], top: float) -> tuple[list[str], float]:
    """Draw one window.

    Returns:
        The SVG elements, and the vertical position below the panel.
    """
    axis, label_top = scale(points), top + PANEL_TITLE
    bottom = label_top + len(points) * ROW + 14 + PLOT
    floor = max(0, min(50, math.floor(min(p.rate for p in points) * 10) * 10 - 10))

    def y(rate: float) -> float:
        return bottom - (rate * 100 - floor) / (100 - floor) * PLOT

    leaders, marks = [], []
    for point, box in label_boxes(points, axis).items():
        x, height = axis.x(point.high), y(point.rate)
        color, ink = (ACCENT, INK) if point.frontier else (GREY, MUTED)
        ends_here = math.isclose(box.right, x)
        style = {
            "text_anchor": "end" if ends_here else "start",
            "fill": ink,
            "font_weight": "600" if point.frontier else "400",
            # The halo keeps a label readable where the leader of another point passes behind it.
            "stroke": SURFACE,
            "stroke_width": "4",
            "paint_order": "stroke",
        }
        leaders += [line((x, label_top + box.bottom), (x, height), GRID)]
        marks += [
            line((axis.x(point.low), height), (x, height), color, 1.5),
            marker(point, x, height),
            text(x if ends_here else box.left, label_top + box.bottom - 5, words(point), **style),
        ]
    heading = text(LEFT, top + 16, title, font_size="14", font_weight="600")
    plot = [*grid(axis, floor, bottom, y), *leaders, *frontier_line(points, axis, y), *marks]
    return [heading, *plot], bottom + PANEL_FOOT


def legend(top: float) -> list[str]:
    """Show each mix of color and fill, so no two entries share a marker.

    Returns:
        The SVG elements.
    """
    sample = Point("", "", "", 1, 1, 1, frontier=True, small_sample=False, doubt="")
    items = (
        (sample, "Frontier, large sample"),
        (sample._replace(small_sample=True), "Frontier, small sample"),
        (sample._replace(frontier=False), "Dominated, large sample"),
        (sample._replace(frontier=False, small_sample=True), "Dominated, small sample"),
    )
    out, x = [], float(LEFT)
    for point, name in items:
        out += [marker(point, x + 6, top), text(x + 18, top + 4, name, fill=MUTED)]
        x += 18 + len(name) * CHAR + 22
    return out


def draw(points: list[Point], panels: Mapping[str, str]) -> str:
    """Draw one panel per window that has a point, or raise ``InputError`` when none has.

    Returns:
        The SVG document.
    """
    InputError.unless(bool(points), "no pair has an accepted outcome, so nothing to draw")
    title = "Cost and merge rate by model and thinking level"
    note = "The windows count spend differently. Compare points only inside one window."
    out = [
        text(LEFT, 30, title, font_size="17", font_weight="600"),
        text(LEFT, 51, note, fill=MUTED),
        text(LEFT - 48, HEADER - 4, "Merged / decided PRs", fill=MUTED, font_size="11"),
        *legend(74),
    ]
    top = float(HEADER + 6)
    for name, dates in panels.items():
        if some := [p for p in points if p.panel == name]:
            part, top = panel(f"{name.title()} window, {dates}", some, top)
            out += part
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {top:.0f}" '
        f'width="{WIDTH}" height="{top:.0f}" role="img" aria-label="{title}" '
        f'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="12" '
        f'fill="{INK}">'
    )
    # The opaque surface keeps the ink readable when GitHub uses its dark theme.
    back = f'<rect width="{WIDTH}" height="{top:.0f}" fill="{SURFACE}"/>'
    return "\n".join([head, back, *out, "</svg>", ""])
