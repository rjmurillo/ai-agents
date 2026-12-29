"""Split a reply into clauses. Quoted, fenced, and open to-do text is left out.

A line over ``MAX_LINE_CHARS`` is no prose, and it would make each finder that
reads the whole line slow, so it is left out too.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

MAX_REPLY_CHARS = 100_000
MAX_LINE_CHARS = 5_000
_FENCE = re.compile(r"[ \t]{0,12}(?:```|~~~)")
_SKIP_LINE = re.compile(r"[ \t]{0,12}(?:>|(?:[-*+]|\d{1,4}[.)])[ \t]{1,4}\[ \])")
_SENTENCE_END = re.compile(r"(?<=[.!?;])[*_`\")]{0,4}[ \t]{1,8}")
_CLAUSE_END = re.compile(r",[ \t]{1,4}(?!\d)|[ \t](?:but|while|although|because|since|which)[ \t]")


@dataclass(frozen=True, slots=True)
class Clause:
    """One clause, its offset in the reply, and the sentence or row it stands in."""

    text: str
    start: int
    sentence: str
    line: str


def _lines(reply: str) -> Iterator[tuple[int, str]]:
    offset = 0
    fenced = False
    for line in reply[:MAX_REPLY_CHARS].split("\n"):
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and len(line) <= MAX_LINE_CHARS and not _SKIP_LINE.match(line):
            yield offset, line
        offset += len(line) + 1


def _pieces(text: str, start: int, pattern: re.Pattern[str]) -> Iterator[tuple[int, str]]:
    position = 0
    for match in pattern.finditer(text):
        yield start + position, text[position : match.start()]
        position = match.end()
    yield start + position, text[position:]


def clauses(reply: str) -> list[Clause]:
    """Every clause of ``reply``, in reading order."""
    found: list[Clause] = []
    for line_start, line in _lines(reply):
        row = line.lstrip().startswith("|")
        cells = _pieces(line, line_start, _CELL) if row else iter([(line_start, line)])
        for cell_start, cell in cells:
            for sentence_start, sentence in _pieces(cell, cell_start, _SENTENCE_END):
                for start, text in _pieces(sentence, sentence_start, _CLAUSE_END):
                    if text.strip():
                        found.append(Clause(text, start, sentence, line))
    return found


_CELL = re.compile(r"\|")
