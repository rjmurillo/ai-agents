"""Split a reply into clauses. Quoted, fenced, and open to-do text is left out.

A line over ``MAX_LINE_CHARS`` is no prose, and it would make each finder that
reads the whole line slow, so it is left out too.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterator

MAX_REPLY_CHARS = 100_000
MAX_LINE_CHARS = 5_000
_FENCE = re.compile(r"[ \t]{0,12}(`{3,}(?=[^`]*$)|~{3,})(.*)")
_SKIP_LINE = re.compile(r"[ \t]{0,12}(?:>|(?:[-*+]|\d{1,4}[.)])[ \t]{1,4}\[ \])")
_SENTENCE_END = re.compile(r"(?<=[.!?;])[*_`\")]{0,4}[ \t]{1,8}")
_CLAUSE_END = re.compile(r",[ \t]{1,4}(?!\d)|[ \t](?:but|while|although|because|since|which)[ \t]")


class Clause(NamedTuple):
    """One clause, its offset in the reply, and the sentence or row it stands in."""

    text: str
    start: int
    sentence: str
    line: str


def _lines(reply: str) -> Iterator[tuple[int, str]]:
    offset = 0
    opener = ""
    # The rest of a cut line can deny its start.
    whole = len(reply) <= MAX_REPLY_CHARS
    text = reply if whole else reply[:MAX_REPLY_CHARS].rpartition("\n")[0]
    for line in text.split("\n"):
        fence = _FENCE.match(line)
        if opener:
            closes = fence and fence.group(1).startswith(opener) and not fence.group(2).strip()
            opener = "" if closes else opener
        elif fence:
            opener = fence.group(1)
        elif len(line) <= MAX_LINE_CHARS and not _SKIP_LINE.match(line):
            yield offset, line
        offset += len(line) + 1


def _pieces(text: str, start: int, pattern: re.Pattern[str]) -> Iterator[tuple[int, str]]:
    position = 0
    for match in pattern.finditer(text):
        yield start + position, text[position : match.start()]
        position = match.end()
    yield start + position, text[position:]


# Every clause of ``reply``, in reading order.
def clauses(reply: str) -> Iterator[Clause]:
    for line_start, line in _lines(reply):
        row = line.lstrip().startswith("|")
        cells = _pieces(line, line_start, _CELL) if row else iter([(line_start, line)])
        for cell_start, cell in cells:
            for sentence_start, sentence in _pieces(cell, cell_start, _SENTENCE_END):
                for start, text in _pieces(sentence, sentence_start, _CLAUSE_END):
                    if text.strip():
                        yield Clause(text, start, sentence, line)


_CELL = re.compile(r"\|")
