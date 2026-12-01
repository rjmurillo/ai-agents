"""Baseline GFM table detection for the citation-freshness gate.

This is the block classifier `citation_tables` used before its scanner.
The gate marks a line as a table row only when this module and the
scanner both mark it. Thus the scanner can remove a row but not add one.
A false row is the unsafe side: the line loses wrap context, so a stale
citation can pass. Its fence and raw HTML rules live in `citation_blocks`,
shared with the scanner.

Known limits: a list item nests at most `_MAX_MARKERS` markers on one line, and
a blockquote inside a list item (or the reverse) ends the inner container at
the quote-depth change. A table indented four or more columns past its
container reads as an indented code block, so it is not detected. A lazy
continuation line reads as a new line outside its container.
"""

from __future__ import annotations

import importlib
import re
from typing import NamedTuple

try:
    from scripts.validation import citation_blocks as _blocks
except ModuleNotFoundError:  # run as a script: scripts/validation is on sys.path
    _blocks = importlib.import_module("citation_blocks")

# Blockquote markers before a line's content: each `>` may follow up to 3
# spaces and take one optional space of its own.
_QUOTE_MARKER = re.compile(r" {0,3}> ?")
_QUOTE_MARKERS = re.compile(r"^(?: {0,3}> ?)*")
_LEADING_WHITESPACE = re.compile(r"^[ \t]*")
# A GFM table delimiter cell: dashes with optional alignment colons.
_DELIMITER_CELL = re.compile(r"^\s*:?-+:?\s*$")
_CELL_PIPE = re.compile(r"(?<!\\)\|")
# A thematic break. Beats a list item on `- - -` and `* * *`.
_BREAK = re.compile(
    r"^\ {0,3}(?:-(?:[\ \t]*-){2,}|\*(?:[\ \t]*\*){2,}|_(?:[\ \t]*_){2,})[\ \t\r]*$"
)
# A list item marker, then either content (after any run of spaces or tabs)
# or the end of the line. A no-break space is content, not a gap.
_LIST_ITEM = re.compile(r"^(?P<marker>[-+*]|\d{1,9}[.)])(?:(?P<gap>[ \t]+)(?=\S)|[ \t\r]*$)")
# One marker per list nesting level, capped so a hostile `- - - - ...` line
# costs a bounded number of slices.
_MAX_MARKERS = 8


class _Unit(NamedTuple):
    """One line a table can contain: its container and its text inside it."""

    key: tuple[int, int]  # (quote depth, list item identity)
    body: str


def _quote_split(line: str, limit: int | None = None) -> tuple[int, str]:
    """Return a line's blockquote depth and the content after its markers.

    With a limit, strip at most that many markers: an open fence or raw HTML
    block owns every `>` past its own quote depth as content.
    """
    if limit is None:
        markers = _QUOTE_MARKERS.match(line)
        prefix = markers.group(0) if markers else ""
        return prefix.count(">"), line[len(prefix) :]
    pos = depth = 0
    while depth < limit and (marker := _QUOTE_MARKER.match(line, pos)):
        pos, depth = marker.end(), depth + 1
    return depth, line[pos:]


def _expand_leading_tabs(body: str) -> str:
    """Turn a line's leading tabs into spaces so indent is a column count."""
    lead = _LEADING_WHITESPACE.match(body)
    prefix = lead.group(0) if lead else ""
    return prefix.expandtabs(4) + body[len(prefix) :] if "\t" in prefix else body


def _split_line(line: str, limit: int | None = None) -> tuple[int, str]:
    """Return a line's quote depth and its content with leading tabs expanded."""
    depth, body = _quote_split(line, limit)
    return depth, _expand_leading_tabs(body)


def _table_cells(body: str) -> list[str] | None:
    """Split a table-shaped body into cells, or return None without a pipe."""
    text = body.strip()
    if not _CELL_PIPE.search(text):
        return None
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    return _CELL_PIPE.split(text)


def _delimiter_cells(body: str) -> list[str] | None:
    """Return a delimiter row's cells, or None when the body is not one.

    A one-cell delimiter may drop its pipes, but only with an alignment
    colon: bare dashes are a setext underline or a thematic break.
    """
    cells = _table_cells(body)
    if cells is None:
        text = body.strip()
        cells = [text] if ":" in text else None
    if cells is None or not all(_DELIMITER_CELL.match(cell) for cell in cells):
        return None
    return cells


def _header_cells(body: str, delimiter_cells: list[str]) -> list[str] | None:
    """Return a header row's cells, or None when the body cannot be one.

    A one-cell header may drop its pipes when the delimiter has one cell.
    """
    cells = _table_cells(body)
    if cells is None and len(delimiter_cells) == 1 and body.strip():
        return [body.strip()]
    return cells


def _opens_table(header: str, delimiter: str) -> bool:
    """Return whether two bodies are a GFM table header and delimiter row."""
    # Four columns of indent make an indented code block, not a table.
    if header.startswith(("    ", "\t")) or delimiter.startswith(("    ", "\t")):
        return False
    delim_cells = _delimiter_cells(delimiter)
    if delim_cells is None:
        return False
    head_cells = _header_cells(header, delim_cells)
    return head_cells is not None and len(head_cells) == len(delim_cells)


class _Scanner(_blocks.BlockScanner):
    """Walk a file once, tracking the containers and raw blocks a line is in."""

    def __init__(self) -> None:
        super().__init__()
        self._prev_key: tuple[int, int] | None = None

    def unit(self, line: str) -> _Unit | None:
        """Return a line as a table candidate, or None when it ends any table."""
        raw = self._raw
        depth, body = _split_line(line, raw.depth if raw else None)
        blank = not body.strip()
        self._leave_items(depth, body, blank)
        if raw and self._in_raw(depth, body, blank):
            self._prev_key = None
            return None
        if raw:
            # The raw block ended on this line, so its quote cap no longer applies.
            depth, body = _split_line(line)
            blank = not body.strip()
            self._leave_items(depth, body, blank)
        inner = body if blank else self._enter_items(body, depth)
        key = (depth, self._owner())
        if not inner.strip() or self._open_block(inner, depth, self._prev_key == key):
            self._prev_key = None
            return None
        self._prev_key = key
        return _Unit(key, inner)

    def _leave_items(self, depth: int, body: str, blank: bool) -> None:
        """Close list items a dedent or a change of quote depth ends."""
        indent = len(body) - len(body.lstrip(" "))
        while self._items and (
            self._items[-1].depth != depth or (not blank and indent < self._base())
        ):
            self._items.pop()

    def _enter_items(self, body: str, depth: int) -> str:
        """Open the list items a line starts and return the text after them."""
        rest = body[self._base() :]
        for _ in range(_MAX_MARKERS):
            indent = len(rest) - len(rest.lstrip(" "))
            marker = _LIST_ITEM.match(rest.lstrip(" "))
            if (
                indent >= 4
                or marker is None
                or _BREAK.match(rest)
                or _delimiter_cells(rest) is not None
            ):
                return rest
            gap = len(marker.group("gap") or "")
            width = indent + len(marker.group("marker")) + (gap if 1 <= gap <= 4 else 1)
            self._items.append(_blocks.Item(self._next_ident, depth, self._base() + width))
            self._next_ident += 1
            rest = rest[width:]
        return rest


def _mark_table(units: list[_Unit | None], rows: list[bool], start: int, end: int) -> None:
    """Mark the table in one block of units, if its first pair opens one."""
    for delimiter in range(start + 1, end + 1):
        header, delim = units[delimiter - 1], units[delimiter]
        if header is None or delim is None or not _opens_table(header.body, delim.body):
            continue
        last = end
        for index in range(delimiter + 1, end + 1):
            unit = units[index]
            if unit is not None and _blocks.HTML_TAG.match(unit.body):
                last = index - 1
                break
        rows[delimiter - 1 : last + 1] = [True] * (last - delimiter + 2)
        return


def table_rows(lines: list[str]) -> list[bool]:
    """Classify every line in one pass: True where it is a GFM table row."""
    scanner = _Scanner()
    units = [scanner.unit(line) for line in lines]
    rows = [False] * len(lines)
    start = 0
    while start < len(lines):
        first = units[start]
        if first is None:
            start += 1
            continue
        end = start
        while end + 1 < len(lines) and (nxt := units[end + 1]) is not None and nxt.key == first.key:
            end += 1
        # The first header and delimiter pair opens the table, which then
        # runs to the end of the block.
        _mark_table(units, rows, start, end)
        start = end + 1
    return rows
