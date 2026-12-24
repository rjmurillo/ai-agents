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

# A fenced finding, the loop's older format. The loop reads it before schema v1 sections.
FINDING_FENCE = re.compile(r"```friction-finding[ \t]*\r?\n(.*?)\r?\n[ \t]*```", re.DOTALL)

_HEADING = re.compile(r"## (.+?)\s*")
# The prefix holds the list markers of a fence that opens inside a list item.
_FENCE_OPEN = re.compile(r"( {0,3}(?:(?:[-*+]|\d{1,9}[.)]) {1,4})*)(`{3,}(?=[^`]*$)|~{3,})")
_FENCE_CLOSE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*")
# Four spaces or a tab before the marker make code, so that line is no bullet.
_BULLET = re.compile(r"( {0,3})([-*] .*)")
_MARKER_WIDTH = 2
_COST_ROW = re.compile(r"- (\S+) (\w+)(.*)")
_COUNT_ROW = re.compile(r"- (\w+): (.*)")
_DECIMAL = re.compile(r"\d[\d,]{0,40}(?:\.\d{1,40})?")
_WHOLE = re.compile(r"\d[\d,]{0,24}")
_PLAIN = re.compile(r"\d{1,25}")
_RATE = re.compile(r"(\d+)/(\d+) \((\d+(?:\.\d)?)%\)")


class Section(NamedTuple):
    """The lines under one heading. ``visible`` leaves out fenced code blocks."""

    lines: list[str]
    visible: list[str]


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


def _closes(line: str, opener: str) -> bool:
    match = _FENCE_CLOSE.fullmatch(line)
    if match is None:
        return False
    return match[1][0] == opener[0] and len(match[1]) >= len(opener)


def _leaves_item(line: str, content: int) -> bool:
    return bool(line.strip()) and len(line) - len(line.lstrip(" ")) < content


def _mark_fences(lines: list[str]) -> list[tuple[str, bool]]:
    """Pair each line with whether it belongs to a fenced code block.

    A fence opens with three or more backticks or tildes and closes with a line of the
    same character, at least as long, and nothing else. An unclosed fence runs to the end
    of the list item that holds it, or of the body, as CommonMark reads it.

    Returns:
        The lines in order, each with its flag. A fence line itself counts as fenced.
    """
    marked = []
    opener, content = "", 0
    for line in lines:
        if opener and not _leaves_item(line, content):
            marked.append((line, True))
            opener = "" if _closes(line[content:], opener) else opener
            continue
        match = _FENCE_OPEN.match(line)
        opener = match[2] if match else ""
        content = len(match[1]) if match and match[1].strip() else 0
        marked.append((line, bool(match)))
    return marked


def unfenced(body: str) -> str:
    """Drop the fenced code blocks, fence lines included.

    Returns:
        The other lines, with LF endings.
    """
    lines = _mark_fences(normalize(body).split("\n"))
    return "\n".join(line for line, fenced in lines if not fenced)


def sections(body: str) -> dict[str, Section]:
    """Map each level-2 heading to its lines, up to the next level-2 heading.

    A heading inside a code fence is text. A heading that repeats adds its lines to the
    first section of that name, so no line is dropped.

    Returns:
        The sections by title.
    """
    found: dict[str, Section] = {}
    current: Section | None = None
    for line, fenced in _mark_fences(normalize(body).split("\n")):
        heading = None if fenced else _HEADING.fullmatch(line)
        if heading:
            current = found.setdefault(heading[1], Section([], []))
        elif current is not None:
            current.lines.append(line)
            if not fenced:
                current.visible.append(line)
    return found


def bullets(section: Section) -> list[str]:
    """Read the section's top-level list items outside code fences.

    An item indented to the text of the item before it is nested, so it is not read: its
    value details the parent and must not count twice.

    Returns:
        Each ``- `` or ``* `` line, without its indent of at most three spaces.
    """
    found: list[str] = []
    content: int | None = None
    for match in filter(None, map(_BULLET.fullmatch, section.visible)):
        indent = len(match[1])
        if content is not None and indent >= content:
            continue
        content = indent + _MARKER_WIDTH
        found.append(match[2].rstrip())
    return found


def is_unmeasured(section: Section) -> bool:
    """Say whether a Measured cost section holds the ``- cost: unmeasured`` line.

    Returns:
        True when the line is there, outside code fences.
    """
    return UNMEASURED_COST in bullets(section)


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
