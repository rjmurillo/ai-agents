"""Match a phrase however a file writes it, for change_record.py.

The text and the phrase are folded in the same way before they are compared, so
a phrase in bold, in a quote, or across two lines is still found.
"""

from __future__ import annotations

import codecs
import re
import unicodedata
from pathlib import PurePosixPath

_PROSE = frozenset({".adoc", ".markdown", ".md", ".mdc", ".mdx", ".rst", ".txt"})

# Marks that change how a word looks and not what it says.
_MARKS = dict.fromkeys(
    map(ord, "*`~\"'\u2018\u2019\u201c\u201d\u00ad\u200b\u200c\u200d\u2060\ufeff")
)
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-")
_LOOKS = {**_MARKS, **_DASHES}
_PROBE_NOISE = "_[]\\"
_PROBE_MARKS = dict.fromkeys(map(ord, _PROBE_NOISE))
_BYTE_NOISE = b"*`~\"'" + _PROBE_NOISE.encode("ascii")

_ESCAPED_MARK = re.compile(r"\\([^\w\s])")
_ESCAPED_SPACE = re.compile(r"\\[nrt]")
_BREAK_TAG = re.compile(r"<br\s*/?>")
_STYLE_TAG = re.compile(r"</?(?:b|code|em|i|kbd|strong|u)>")
_LINK_TARGET = re.compile(r"\]\([^()\n]*\)|\]\[[^\]\n]*\]")
_LINK_EDGE = re.compile(r"\](?=[(\[])")
_EDGE_UNDERSCORE = re.compile(r"(?<!\w)_+|(?<!_)_+(?!\w)")
# A phrase can wrap onto a quoted, commented, or listed line.
_LINE_LEAD = re.compile(r"^[ \t>#/|+-]+", re.MULTILINE)

_QUOTE = re.compile(r"^\s*(?:>\s*)+")
_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)])\s")
# A line that ends the paragraph above it: blank, heading, rule, fence, or table row.
_ALONE = re.compile(r"\s*(?:$|#|=+\s*$|(?:[-*_]\s*){3,}$|```|~~~)|.*\|")


class RecordError(ValueError):
    """The record or the repository cannot be read as documented."""


def raw_words(data: bytes) -> str:
    """The bytes in lower case with the marks inside words removed, for a fast first look."""
    return data.replace(b"\0", b"").lower().translate(None, _BYTE_NOISE).decode("latin-1")


def bare_words(folded: str) -> str:
    """The same first look for text that `plain` folded."""
    return folded.translate(_PROBE_MARKS)


def decode(data: bytes) -> list[str]:
    """Each reading of a file that can hold text. More than one when the encoding is unknown."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return [data.decode("utf-16", "replace")]
    # UTF-16 with no mark holds a NUL beside each ASCII letter.
    data = data.replace(b"\0", b"")
    try:
        return [data.decode("utf-8-sig")]
    except UnicodeDecodeError:
        return [data.decode("utf-8", "replace"), data.decode("latin-1")]


def _newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def plain(text: str) -> str:
    """Fold case, letter forms, quotes, dashes, and emphasis marks. Keep each newline."""
    text = _newlines(text)
    if "\\" in text:
        text = _ESCAPED_MARK.sub(r"\1", text)
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text)
    return text.casefold().translate(_LOOKS)


def _words(folded: str, *, targets: bool) -> str:
    """Remove line leads, tags, and link marks. Keep each newline.

    A link target can hold the old value, and it can also stand between two
    words of a phrase. The caller searches the text with and without targets.
    """
    text = _ESCAPED_SPACE.sub(" ", folded)
    text = _STYLE_TAG.sub("", _BREAK_TAG.sub(" ", text))
    text = _LINK_EDGE.sub(" ", text) if targets else _LINK_TARGET.sub("", text)
    for mark in "[]\\":
        text = text.replace(mark, "")
    return _LINE_LEAD.sub("", _EDGE_UNDERSCORE.sub("", text))


def folds(folded: str) -> list[str]:
    """The text with link targets, and without them when that differs."""
    with_targets = _words(folded, targets=True)
    if "](" not in folded and "][" not in folded:
        return [with_targets]
    return [with_targets, _words(folded, targets=False)]


class Phrase:
    """One phrase, matched without regard to case, marks, or line breaks."""

    def __init__(self, text: str, where: str) -> None:
        self.text = text
        folded = _words(plain(text), targets=True)
        words = folded.split()
        if not any(char.isalnum() for char in folded):
            raise RecordError(f"{where} must hold at least one word: {text!r}")
        body = r"\s+".join(re.escape(word) for word in words)
        # The fold removes `--` from `--strict` at a line start and nowhere else.
        lead = _LINE_LEAD.match(plain(text).lstrip())
        if lead and not lead.group()[-1].isspace():
            body = f"(?:^|{re.escape(lead.group().split()[-1])}){body}"
        self._pattern = re.compile(body, re.MULTILINE)
        self._probes = frozenset(re.findall(r"[a-z0-9]+", folded))

    def may_stand_in(self, words: str) -> bool:
        """False when a word of the phrase is absent, so no pattern search is needed."""
        return all(probe in words for probe in self._probes)

    def lines(self, texts: list[str]) -> list[tuple[int, int]]:
        """The first and last line index of each match."""
        spans = set()
        for text in texts:
            for match in self._pattern.finditer(text):
                first = text.count("\n", 0, match.start())
                spans.add((first, first + match.group().count("\n")))
        return sorted(spans)

    def found_in(self, data: bytes) -> bool:
        return any(self.lines(folds(plain(text))) for text in decode(data))


def _block_ids(lines: list[str], prose: bool) -> list[int]:
    """Number the paragraph, list item, table row, or heading that holds each line."""
    ids: list[int] = []
    current = 0
    closed = True
    for line in lines:
        bare = _QUOTE.sub("", line)
        alone = not prose or _ALONE.match(bare) is not None
        if alone or closed or _ITEM.match(bare):
            current += 1
        ids.append(current)
        closed = alone
    return ids


def _is_prose(name: str) -> bool:
    path = PurePosixPath(name)
    return PurePosixPath(path.stem if path.suffix == ".tmpl" else path).suffix.lower() in _PROSE


class History:
    """The dated blocks of one file, where old text can stay."""

    def __init__(self, name: str, text: str, markers: list[str]) -> None:
        self._dated: set[int] = set()
        self._ids: list[int] = []
        if markers:
            lines = _newlines(text).split("\n")
            self._ids = _block_ids(lines, _is_prose(name))
            self._dated = {
                block
                for block, line in zip(self._ids, lines, strict=True)
                if any(marker in line for marker in markers)
            }

    def excuses(self, first: int, last: int) -> bool:
        """True when each block that the match touches carries a marker."""
        return bool(self._ids) and set(self._ids[first : last + 1]) <= self._dated
