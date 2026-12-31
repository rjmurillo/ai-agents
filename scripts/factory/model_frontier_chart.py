"""Draw the model frontier as an SVG file that GitHub shows in light and dark themes.

Color says if a point is on the frontier. Fill says if its sample is large enough. Every point
has a text label, so no reader needs the color.
"""

from __future__ import annotations

import math
from html import escape
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Mapping

WIDTH = 880
LEFT, RIGHT = 64, 856
HEADER = 104
PANEL_TITLE = 34
ROW = 19
PLOT = 150
PANEL_FOOT = 62
# The label font is 12 px. This is a wide estimate, so real text is never longer.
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
    provisional: bool
    firm: bool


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


def line(x1: float, y1: float, x2: float, y2: float, color: str, width: float = 1) -> str:
    """Draw one line.

    Returns:
        The SVG element.
    """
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
    doubt = "provisional" if point.provisional else "dominated by small samples only"
    return f"{point.name}: {point.detail}" + ("" if point.firm else f" ({doubt})")


def label_boxes(points: list[Point], axis: Scale) -> dict[Point, Box]:
    """Place one label per row above the plot, so no label or leader crosses another.

    Labels in the left half run to the right, and labels in the right half run to the left.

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
        start = x if point in left else x - width
        boxes[point] = Box(start, row * ROW, start + width, (row + 1) * ROW)
    return boxes


def marker(point: Point, x: float, y: float) -> str:
    """Draw a point: blue on the frontier, hollow when provisional.

    Returns:
        The SVG element.
    """
    color = ACCENT if point.frontier else GREY
    fill = SURFACE if point.provisional else color
    return (
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{fill}" stroke="{color}" '
        f'stroke-width="2.5"/>'
    )


def frontier_line(points: list[Point], axis: Scale, y_of: Mapping[Point, float]) -> list[str]:
    """Draw the best rate that each price has reached.

    Returns:
        The SVG elements.
    """
    out = []
    best = sorted((p for p in points if p.frontier), key=lambda p: (p.high, -p.rate))
    for point, after in zip(best, [*best[1:], None], strict=True):
        end = axis.x(after.high) if after else RIGHT
        out.append(line(axis.x(point.high), y_of[point], end, y_of[point], ACCENT, 2))
        if after:
            out.append(line(end, y_of[point], end, y_of[after], ACCENT, 2))
    return out


def panel(title: str, points: list[Point], top: float) -> tuple[list[str], float]:
    """Draw one window.

    Returns:
        The SVG elements, and the vertical position below the panel.
    """
    axis, out = scale(points), [text(LEFT, top + 16, title, font_size="14", font_weight="600")]
    label_top = top + PANEL_TITLE
    plot_top = label_top + len(points) * ROW + 14
    bottom = plot_top + PLOT
    floor = min(50, math.floor(min(p.rate for p in points) * 10) * 10 - 10)
    floor = max(0, floor)

    def y(rate: float) -> float:
        return bottom - (rate * 100 - floor) / (100 - floor) * PLOT

    for percent in range(floor, 101, 10):
        out.append(line(LEFT, y(percent / 100), RIGHT, y(percent / 100), GRID))
        style = {"text_anchor": "end", "fill": MUTED, "font_size": "11"}
        out.append(text(LEFT - 8, y(percent / 100) + 4, f"{percent}%", **style))
    for power in range(axis.first, axis.last + 1):
        x = axis.x(10**power)
        out.append(line(x, bottom, x, bottom + 5, GREY))
        style = {"text_anchor": "middle", "fill": MUTED, "font_size": "11"}
        out.append(text(x, bottom + 18, f"${10**power:g}", **style))
    out.append(line(LEFT, bottom, RIGHT, bottom, GREY))
    axis_name = "List-price USD per merged PR, log scale (left is better)"
    out.append(text((LEFT + RIGHT) / 2, bottom + 38, axis_name, text_anchor="middle", fill=MUTED))

    boxes, y_of = label_boxes(points, axis), {p: y(p.rate) for p in points}
    out += [
        line(axis.x(p.high), label_top + boxes[p].bottom, axis.x(p.high), y_of[p], GRID)
        for p in points
    ]
    out += frontier_line(points, axis, y_of)
    for point in points:
        x, height = axis.x(point.high), y_of[point]
        color = ACCENT if point.frontier else GREY
        out.append(line(axis.x(point.low), height, x, height, color, 1.5))
        out.append(marker(point, x, height))
        box = boxes[point]
        anchor = "start" if box.left == x else "end"
        style = {"text_anchor": anchor, "fill": INK if point.frontier else MUTED}
        if point.frontier:
            style["font_weight"] = "600"
        out.append(text(x, label_top + box.bottom - 5, words(point), **style))
    return out, bottom + PANEL_FOOT


def legend(top: float) -> list[str]:
    """Explain the color and the fill.

    Returns:
        The SVG elements.
    """
    sample = Point("", "", "", 1, 1, 1, frontier=True, provisional=True, firm=False)
    items = (
        (sample, "On the frontier"),
        (sample._replace(frontier=False), "Dominated"),
        (sample._replace(frontier=False, provisional=False), "Filled: large sample"),
        (sample._replace(frontier=False), "Hollow: small sample, provisional"),
    )
    out, x = [], float(LEFT)
    for point, name in items:
        out += [marker(point, x + 6, top), text(x + 18, top + 4, name, fill=MUTED)]
        x += 18 + len(name) * CHAR + 22
    return out


def draw(points: list[Point], panels: Mapping[str, str]) -> str:
    """Draw one panel per window that has a point.

    Returns:
        The SVG document.

    Raises:
        ValueError: When no window has a point.
    """
    if not points:
        raise ValueError("no pair has an accepted outcome, so there is nothing to draw")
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
