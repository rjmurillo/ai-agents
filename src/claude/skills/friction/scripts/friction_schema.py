"""The one parser of friction schema v1: sections, code fences, bullets, and numbers.

The filing gate (``validate_issue.py``) and the factory loop (``loop_judge.py`` and
``loop_queue.py``) both read an issue body through this module, so a body that passes the
gate is a body the loop reads the same way. The module returns plain data and holds no
policy: the gate decides what to refuse, and the loop's config names its units and keys.

Standard library only at import time, because the gate ships in the plugin roots.
"""

from __future__ import annotations

import re
from typing import NamedTuple

COST_SECTION = "Measured cost"
EVIDENCE_SECTION = "Evidence"
ROOT_CAUSE_SECTION = "Suspected root cause"
UNMEASURED_COST = "- cost: unmeasured"
# The largest values the loop ranks. The gate refuses a larger one.
MAX_COUNT = 10**9
MAX_COST_VALUE = 10**12
# The units the loop counts. ``judge_format.cost_units`` in its blueprint maps the same names
# to cost parts and does not ship with the skill, so a test holds the two equal.
COST_UNITS = frozenset(
    {
        "blocked_hours",
        "excess_fresh_tokens",
        "excess_tokens",
        "failed_requests",
        "failed_tool_calls",
        "failed_tool_calls_events",
        "fresh_tokens",
        "iteration_cycles_events",
        "retries",
        "rework_events",
        "runner_minutes_on_failed_runs",
        "session_tokens",
        "tokens",
        "wall_minutes",
    }
)

# A fenced finding, the loop's older format. The loop reads it before schema v1 sections.
FINDING_FENCE = re.compile(r"```friction-finding[ \t]*\r?\n(.*?)\r?\n[ \t]*```", re.DOTALL)

_HEADING = re.compile(r"## (.*\S)")
_LIST_MARKER = r"(?:[-*+]|\d{1,9}[.)])"
_ITEM = re.compile(rf" {{0,3}}{_LIST_MARKER}(?= |$)")
_MARKERS = re.compile(rf"(?:{_LIST_MARKER} +)*")
_FENCE_OPEN = re.compile(r"(`{3,}(?=[^`]*$)|~{3,})")
_SUBHEADING = re.compile(r"#{1,6}(?: |$)")
_BULLET = re.compile(r"[-*] .*")
_TAB_WIDTH = 4
# Four columns before a marker or a fence make indented code. So do five after a marker.
_CODE_INDENT = 4
_COST_ROW = re.compile(r"- (\S+) (\w+)(.*)")
_COUNT_ROW = re.compile(r"- (\w+): (.*)")
_DECIMAL = re.compile(r"\d[\d,]{0,40}(?:\.\d{1,40})?")
_WHOLE = re.compile(r"\d[\d,]{0,24}")
_PLAIN = re.compile(r"\d{1,25}")
_RATE = re.compile(r"(\d+)/(\d+) \((\d+(?:\.\d)?)%\)")


class Section(NamedTuple):
    """The lines under one heading, and the top-level list items among them."""

    lines: list[str]
    bullets: list[str]


class CostRow(NamedTuple):
    """One ``- <value> <unit> <rest>`` line. ``value`` is raw text, not yet a number."""

    value: str
    unit: str
    rest: str


class CountRow(NamedTuple):
    """One ``- <key>: <value>`` line. ``value`` is raw text."""

    key: str
    value: str


class RateParts(NamedTuple):
    """The three numbers of a ``failure_rate`` value, as raw text."""

    failed: str
    total: str
    percent: str


NO_SECTION = Section([], [])


def normalize(body: str) -> str:
    """Give every line an LF ending.

    Returns:
        The body without carriage returns.
    """
    return body.replace("\r\n", "\n").replace("\r", "\n")


class _Line(NamedTuple):
    """One body line: whether a code fence holds it, and its text as a top-level bullet."""

    text: str
    fenced: bool
    bullet: str


class _Scanner:
    """Read a body line by line, as CommonMark nests lists and code fences.

    ``item`` is the column where the text of the open top-level list item starts, 0 outside
    a list. A line indented to it belongs to the item. ``fence`` is the opener of the open
    code fence, empty outside one. A fence inside an item ends with the item.
    """

    def __init__(self) -> None:
        self.item = 0
        self.fence = ""
        self.after_blank = True

    def read(self, text: str) -> _Line:
        line = text.expandtabs(_TAB_WIDTH)
        blank = not line.strip()
        indent = len(line) - len(line.lstrip(" "))
        if self.fence and (blank or indent >= self.item):
            self._close_fence(line.strip(), indent)
            return _Line(text, fenced=True, bullet="")
        # A line that leaves the item of an open fence ends both.
        self.after_blank = self.after_blank or bool(self.fence)
        self.fence = ""
        starts_item = self._track_item(line, indent) if not blank else False
        self.after_blank = blank
        if self._open_fence(line, indent):
            return _Line(text, fenced=True, bullet="")
        if not starts_item or not _BULLET.fullmatch(line.strip()):
            return _Line(text, fenced=False, bullet="")
        # Tabs count as columns only for nesting. The bullet keeps the text as written.
        raw = text.strip()
        return _Line(text, fenced=False, bullet=f"{raw[0]} {raw[2:]}")

    def _close_fence(self, stripped: str, indent: int) -> None:
        run = len(stripped) >= len(self.fence) and not stripped.strip(self.fence[0])
        if run and (self.item or indent < _CODE_INDENT):
            self.fence = ""
            # Text after a closed fence starts a new block, as it does after a blank line.
            self.after_blank = True

    def _track_item(self, line: str, indent: int) -> bool:
        """Update the open item for a line outside a fence.

        Returns:
            True when the line starts a new top-level item.
        """
        if self.item and indent >= self.item:
            return False
        marker = _ITEM.match(line)
        stripped = line.lstrip()
        if marker:
            rest = line[marker.end() :]
            gap = len(rest) - len(rest.lstrip(" "))
            self.item = marker.end() + (gap if rest.strip() and gap <= _CODE_INDENT else 1)
        elif self.after_blank or _SUBHEADING.match(stripped) or _FENCE_OPEN.match(stripped):
            self.item = 0
        return marker is not None

    def _open_fence(self, line: str, indent: int) -> bool:
        if not self.item and indent >= _CODE_INDENT:
            return False
        stripped = line.lstrip()
        match = _FENCE_OPEN.match(_MARKERS.sub("", stripped, count=1) if self.item else stripped)
        self.fence = match[1] if match else ""
        return bool(match)


def _scan(body: str) -> list[_Line]:
    scanner = _Scanner()
    return [scanner.read(text) for text in normalize(body).split("\n")]


def unfenced(body: str) -> str:
    """Drop the fenced code blocks, fence lines included.

    Returns:
        The other lines, with LF endings.
    """
    return "\n".join(line.text for line in _scan(body) if not line.fenced)


def sections(body: str) -> dict[str, Section]:
    """Map each level-2 heading to its lines, up to the next level-2 heading.

    A heading inside a code fence is text. A heading that repeats adds its lines to the
    first section of that name, so no line is dropped. ``bullets`` holds each ``- `` or
    ``* `` item with at most three spaces before it. An item nested under another one
    details its parent and must not count twice, so it is left out.

    Returns:
        The sections by title.
    """
    found: dict[str, Section] = {}
    current = Section([], [])
    for line in _scan(body):
        heading = None if line.fenced else _HEADING.fullmatch(line.text.rstrip())
        if heading:
            current = found.setdefault(heading[1], Section([], []))
            continue
        current.lines.append(line.text)
        if line.bullet:
            current.bullets.append(line.bullet)
    return found


def is_unmeasured(section: Section) -> bool:
    """Say whether a Measured cost section holds the ``- cost: unmeasured`` line.

    Returns:
        True when the line is there, outside code fences.
    """
    return UNMEASURED_COST in section.bullets


def cost_row(line: str) -> CostRow | None:
    """Read one bullet shaped like a cost, whatever its value text is.

    Returns:
        The parts, or None when the line is not ``- <value> <unit>``.
    """
    match = _COST_ROW.fullmatch(line)
    return CostRow(match[1], match[2], match[3]) if match else None


def count_row(line: str) -> CountRow | None:
    """Read one ``- <key>: <value>`` bullet of an Evidence section.

    Returns:
        The key and the raw value text, or None for any other line.
    """
    match = _COUNT_ROW.fullmatch(line)
    return CountRow(match[1], match[2]) if match else None


def cost_number(text: str) -> float | None:
    """Read a cost value: digits with optional commas and decimals.

    Returns:
        The number, or None when the text is not one or has too many digits.
    """
    return float(text.replace(",", "")) if _DECIMAL.fullmatch(text) else None


def whole_number(text: str) -> int | None:
    """Read a count with optional commas, as bodies older than schema v1 write it.

    Returns:
        The count, or None when the text is not one or has too many digits.
    """
    return int(text.replace(",", "")) if _WHOLE.fullmatch(text) else None


def plain_count(text: str) -> int | None:
    """Read a schema v1 count: digits only.

    Returns:
        The count, or None when the text is not one or has too many digits.
    """
    return int(text) if _PLAIN.fullmatch(text) else None


def rate_parts(text: str) -> RateParts | None:
    """Split a ``<failed>/<total> (<percent>%)`` value.

    Returns:
        The three numbers as text, or None when the value has another shape.
    """
    match = _RATE.fullmatch(text)
    return RateParts(match[1], match[2], match[3]) if match else None
