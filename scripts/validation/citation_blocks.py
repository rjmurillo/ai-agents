"""GFM block rules the two citation table classifiers share.

`citation_tables` and `citation_tables_baseline` both skip fences and raw HTML
blocks, and both end a table at a block start. This module holds those rules
and `BlockScanner`, the part of a line walk that tracks open list items and
the open fence or raw HTML block. Each classifier subclasses it.
"""

from __future__ import annotations

import re
from typing import NamedTuple

# A fence opener and closer. A backtick info string has no backtick: ```x``` is text.
FENCE_OPEN = re.compile(r"^ {0,3}(?:(?P<tick>`{3,})[^`]*|(?P<tilde>~{3,}).*)$")
FENCE_CLOSE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})[ \t\r]*$")
# Non-HTML block starts that end a table: an ATX heading (citation_anchors.
# _ATX_HEADING without quotes) or a thematic break. Lists and fences go first.
INTERRUPTER = re.compile(
    r"""^\ {0,3}(?:
        \#{1,6}(?:[\ \t\r]|$)
        | (?:-(?:[\ \t]*-){2,}|\*(?:[\ \t]*\*){2,}|_(?:[\ \t]*_){2,})[\ \t\r]*$
    )""",
    re.VERBOSE,
)
# Raw HTML blocks of GFM types 1 to 5: a start pattern and the lowercase end
# strings. The block runs through blank lines to the first line holding one,
# maybe the opener's own; a substring test is the whole rule (`--!>` does not
# end a comment).
_HTML_RAW = (
    (
        re.compile(r"(?i)^ {0,3}<(?:script|pre|style|textarea)(?:\s|>|$)"),
        ("</script>", "</pre>", "</style>", "</textarea>"),
    ),
    (re.compile(r"^ {0,3}<!--"), ("-->",)),
    (re.compile(r"^ {0,3}<\?"), ("?>",)),
    (re.compile(r"^ {0,3}<![A-Za-z]"), (">",)),
    (re.compile(r"^ {0,3}<!\[CDATA\["), ("]]>",)),
)
# Type 6: a block-level tag name. The block ends at a blank line.
_HTML_BLOCK = re.compile(
    r"""^\ {0,3}(?i:</?(?:address|article|aside|base|basefont|blockquote|body|caption|center
        |col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure
        |footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li
        |link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search
        |section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)
        (?:\s|/?>|$))""",
    re.VERBOSE,
)
# Type 7: one complete open or closing tag alone on its line. It cannot
# interrupt a paragraph, but it ends a table and opens a block after a blank
# line. Each attribute starts with a gap and holds no nested quantifier on
# the same characters, so a hostile line scans in linear time.
_ATTRIBUTE = (
    r"""[ \t]+[A-Za-z_:][A-Za-z0-9_.:-]*"""
    r"""(?:[ \t]*=[ \t]*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?"""
)
HTML_TAG = re.compile(
    r"^ {0,3}(?:<(?!(?i:script|style|pre|textarea)(?![A-Za-z0-9-]))[A-Za-z][A-Za-z0-9-]*"
    rf"(?:{_ATTRIBUTE})*[ \t]*/?>"
    r"|</(?!(?i:script|style|pre|textarea)(?![A-Za-z0-9-]))[A-Za-z][A-Za-z0-9-]*[ \t]*>)"
    r"[ \t\r]*$"
)


class Item(NamedTuple):
    """An open list item: its identity, quote depth, and content column."""

    ident: int
    depth: int
    offset: int


class Raw(NamedTuple):
    """An open fence or raw HTML block, and the container it sits in."""

    depth: int
    item: int
    fence: str  # the opener's fence characters; empty for raw HTML
    end: tuple[str, ...] | None  # raw HTML types 1 to 5; None ends at a blank line


def html_start(body: str, paragraph_open: bool) -> tuple[bool, tuple[str, ...] | None, bool]:
    """Classify a body as a raw HTML block start: whether it starts one, its end
    strings (None for types 6 and 7, which end at a blank line), and whether it
    runs past this line. Type 7 cannot interrupt a paragraph (`paragraph_open`).
    """
    for start, end in _HTML_RAW:
        match = start.match(body)
        if match:
            return True, end, not has_end(body[match.end() :], end)
    if _HTML_BLOCK.match(body) or (not paragraph_open and HTML_TAG.match(body)):
        return True, None, True
    return False, None, False


def has_end(text: str, end: tuple[str, ...]) -> bool:
    """Return whether a line contains one of a raw HTML block's end strings."""
    lowered = text.lower()
    return any(marker in lowered for marker in end)


def closes(closer: str, opener: str) -> bool:
    """Return whether a fence line closes an opener: same character, no shorter."""
    return closer[0] == opener[0] and len(closer) >= len(opener)


class BlockScanner:
    """Track the open list items and the open fence or raw HTML block of a walk."""

    def __init__(self) -> None:
        self._items: list[Item] = []
        self._raw: Raw | None = None
        self._next_ident = 1

    def _owner(self) -> int:
        """Return the identity of the innermost open list item, 0 for none."""
        return self._items[-1].ident if self._items else 0

    def _base(self) -> int:
        """Return the column where the innermost open list item's content starts."""
        return self._items[-1].offset if self._items else 0

    def _in_raw(self, depth: int, body: str, blank: bool) -> bool:
        """Consume a line that stays inside the open fence or raw HTML block."""
        raw = self._raw
        if raw is None:
            return False
        owner_open = raw.item == 0 or any(item.ident == raw.item for item in self._items)
        if depth < raw.depth or not owner_open:
            self._raw = None
            return False
        if blank:
            if raw.end is None and not raw.fence:
                self._raw = None
            return True
        inner = body[self._base() :]
        if raw.fence:
            closer = FENCE_CLOSE.match(inner) if depth == raw.depth else None
            if closer and closes(closer.group("fence"), raw.fence):
                self._raw = None
        elif raw.end is not None and has_end(inner, raw.end):
            self._raw = None
        return True

    def _open_block(self, inner: str, depth: int, paragraph_open: bool) -> bool:
        """Open a fence or raw HTML block, or report another block start."""
        fence = FENCE_OPEN.match(inner)
        if fence:
            opener = fence.group("tick") or fence.group("tilde")
            self._raw = Raw(depth, self._owner(), opener, None)
            return True
        started, end, stays_open = html_start(inner, paragraph_open)
        if started:
            self._raw = Raw(depth, self._owner(), "", end) if stays_open else None
            return True
        return bool(INTERRUPTER.match(inner))
