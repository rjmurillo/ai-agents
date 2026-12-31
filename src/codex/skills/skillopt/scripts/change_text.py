"""Match a phrase however a file writes it, for change_record.py.

The text and the phrase are folded in the same way before they are compared, so
a phrase in bold, in a quote, or across two lines is still found. The fold
removes marks only. A line lead such as `> ` or `# ` is part of the pattern and
stays in the text, because `/` and `--` can also start a word.
"""

from __future__ import annotations

import codecs
import html
import re
import unicodedata
from functools import lru_cache
from pathlib import PurePosixPath
from typing import NoReturn

_PROSE = frozenset({".adoc", ".markdown", ".md", ".mdc", ".mdx", ".rst", ".txt"})

# Marks that change how a word looks and not what it says.
_MARKS = dict.fromkeys(
    map(ord, "*`\"'\u2018\u2019\u201c\u201d\u00ad\u200b\u200c\u200d\u2060\ufeff")
)
_DASHES = {ord(dash): "-" for dash in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"}
_LOOKS = {**_MARKS, **_DASHES}

# A string inside a string doubles each backslash, so a run counts as one.
_BACKSLASHES = re.compile(r"\\{2,}")
_ESCAPED_CHARS = re.compile(r"(?:\\u[0-9a-fA-F]{4})+")
_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]*);")
_ESCAPED_MARK = re.compile(r"\\([^\w\s]|_)")
# The `f` of a string literal that continues on its own line.
_STRING_PREFIX = re.compile(r"^([ \t]*(?:\+[ \t]*)?)[bBfFrRuU]{1,2}(?=[\"'])", re.MULTILINE)
_BREAK_TAG = re.compile(r"<br[ \t]*/?>")
_AUTOLINK = re.compile(r"<((?:https?|mailto):[^<>\s]*)>")
_STYLE_TAG = re.compile(r"</?(?:b|code|em|i|kbd|strong|u)>")
_LINK_TARGET = re.compile(r"\]\((?:[^()\n]|\([^()\n]*\))*\)|\]\[[^\]\n]*\]")
# The bracket of `a[i][j]` follows a word, so it is code and not a link.
_NAMED_LINK = re.compile(r"(?<![^\W_])(?<![\])])\[(?:[^\[\]]|\[[^\[\]]*\])*\]\[")
_LINK_EDGE = re.compile(r"\](?=[(\[])")
_BRACKETS = dict.fromkeys(map(ord, "[]"))
_UNDERSCORES = re.compile(r"_+")

# Between two words: spaces, or line breaks that a quote, comment, or list mark
# can follow. A string literal writes a break as `\n` and can join its lines
# with `+`. The limits keep a hostile file from slowing the search.
_SPACE = r"(?:[^\S\n]|\\t)"
_LEAD = rf"(?:{_SPACE}|[>#/|;+-]){{0,200}}"
_GAP = rf"(?:{_SPACE}{{0,200}}(?:\+{_SPACE}{{0,200}})?(?:(?:\\?\n|\\[nr]){_LEAD}){{1,20}}|{_SPACE}{{1,200}})"
_LEAD_WORD = re.compile(r"[>#/|;+-]+")
# A line can break after the hyphen of `pre-commit`.
_INNER_HYPHEN = re.compile(r"(?<=\w)\\-(?=\w)")
_HYPHEN = rf"\-(?:\n{_LEAD})?"

_QUOTE = re.compile(r"^\s*(?:>\s*)+")
_ITEM = re.compile(r"\s*(?:[-+\u2022]|\*+|\.+|(?:\d+|[A-Za-z])[.)])\s")
# A backtick fence has no backtick after it, or the line is a code span.
_FENCE = re.compile(r"\s*(?:(?:[-+*]|\d+[.)])\s+)*(`{3,}(?=[^`]*$)|~{3,})\s*(.*)")
# A line that ends the paragraph above it: blank, heading, or rule.
_ALONE = re.compile(r"\s*(?:$|#{1,6}(?:\s|$)|=+\s*$|(?:[-*_]\s*){3,}$)")
_CODE_SPAN = re.compile(r"`[^`\n]*`")


class RecordError(ValueError):
    """The record or the repository cannot be read as documented."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def refuse(message: str, cause: BaseException | None = None) -> NoReturn:
    raise RecordError(message) from cause


def decode(data: bytes) -> list[str]:
    # Each reading of a file that can hold text. More than one when the encoding is unknown.
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return [data.decode("utf-16", "replace")]
    # UTF-16 with no mark holds a NUL beside each ASCII letter.
    data = data.replace(b"\0", b"")
    try:
        return [data.decode("utf-8-sig")]
    except UnicodeDecodeError:
        return [data.decode("utf-8", "replace"), data.decode("cp1252", "replace")]


def _newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _one_line(text: str) -> str:
    # A decoded escape must not add a line, because items name line numbers.
    return "".join(" " if char.isspace() else char for char in text)


def _escaped(match: re.Match[str]) -> str:
    # A run is read at once, because a symbol outside the first plane takes two escapes.
    units = bytes.fromhex(match[0].replace("\\", "").replace("u", ""))
    return _one_line(units.decode("utf-16-be", "replace"))


def _plain(text: str) -> str:
    # Folds case, letter forms, escapes, quotes, dashes, and emphasis. Keeps each newline.
    text = _newlines(text)
    if "\\" in text:
        text = _ESCAPED_CHARS.sub(_escaped, _BACKSLASHES.sub(r"\\", text))
        text = _ESCAPED_MARK.sub(r"\1", text)
    if "&" in text:
        text = _ENTITY.sub(lambda match: _one_line(html.unescape(match[0])), text)
    text = _STRING_PREFIX.sub(r"\1", text)
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text)
    return text.casefold().translate(_LOOKS).replace("~~", "")


def _inner_only(match: re.Match[str]) -> str:
    # Keeps the underscores of `a_name`, and drops the ones that make `_a word_` slanted.
    text, start, end = match.string, match.start(), match.end()
    before = start > 0 and text[start - 1].isalnum()
    after = end < len(text) and text[end].isalnum()
    return match[0] if before and after else ""


# Several phrases can need one file in turn, and this step is the slow one.
@lru_cache(maxsize=2)
def _upright(text: str) -> str:
    return _UNDERSCORES.sub(_inner_only, text)


def folds(text: str) -> list[str]:
    # The folded text with link targets, and without them when that differs.
    # A link target can hold the old value, and it can also stand between two
    # words of a phrase.
    text = _plain(text)
    if "<" in text:
        text = _STYLE_TAG.sub("", _BREAK_TAG.sub(" ", _AUTOLINK.sub(r"\1", text)))
    readings = [text]
    if "](" in text or "][" in text:
        readings = [_LINK_EDGE.sub(" ", text), _LINK_TARGET.sub("", text)]
    return [reading.translate(_BRACKETS) for reading in readings]


def has_link(text: str) -> bool:
    # True for a phrase that holds a Markdown link, so it names a text and a target.
    return "](" in text or _NAMED_LINK.search(text) is not None


def _phrase_words(folded: str) -> list[str]:
    # The words without the list, quote, or comment marks that lead the lines.
    words: list[str] = []
    for line in folded.split("\n"):
        parts = line.split()
        while len(parts) > 1 and _LEAD_WORD.fullmatch(parts[0]):
            del parts[0]
        words += parts
    return words


def _number_edges(first: str, last: str) -> tuple[str, str]:
    # Patterns that keep a phrase from matching inside a longer number.
    # `limit is 30` is not in `limit is 300` or `limit is 30.5`. `python 3.13` is
    # in `python 3.13.2`. A comma ends a number, because `ports 80,443` holds two.
    start = r"(?<!\d)(?<!\d\.)" if first[0].isdigit() else ""
    end = ""
    if tail := re.search(r"\d+(?:\.\d+)*$", last):
        end = r"(?!\d)" if "." in tail[0] else r"(?!\.?\d)"
    return start, end


class Phrase:
    """One phrase, matched without regard to case, marks, or line breaks."""

    def __init__(self, text: str, where: str) -> None:
        self.text = text
        words = _phrase_words(_upright(folds(text)[0]))
        if not any(char.isalnum() for word in words for char in word):
            refuse(f"{where} must hold at least one word: {text!r}")
        parts = (_INNER_HYPHEN.sub(lambda _: _HYPHEN, re.escape(word)) for word in words)
        start, end = _number_edges(words[0], words[-1])
        self._pattern = re.compile(start + _GAP.join(parts) + end)
        self._probes = frozenset(re.findall(r"[a-z0-9]+", " ".join(words)))

    def lines(self, texts: list[str]) -> list[tuple[int, int]]:
        # The first and last line index of each match in the output of `folds`.
        spans = set()
        for text in texts:
            # Most files lack a word of the phrase, and this look is much faster.
            if not all(probe in text for probe in self._probes):
                continue
            upright = _upright(text)
            first = seen = 0
            for match in self._pattern.finditer(upright):
                first += upright.count("\n", seen, match.start())
                seen = match.start()
                spans.add((first, first + match.group().count("\n")))
        return sorted(spans)

    def found_in(self, data: bytes) -> bool:
        return any(self.lines(folds(text)) for text in decode(data))


def _front_matter(lines: list[str]) -> int:
    # The number of lines in a leading `---` block. Each one is a field of its own.
    if lines[0].rstrip() != "---":
        return 0
    ends = (index for index, line in enumerate(lines[1:], 2) if line.rstrip() == "---")
    return next(ends, 0)


def _fence_after(line: str, fence: str) -> str:
    # The marks of the code fence that is open after this line, or nothing.
    found = _FENCE.match(line)
    if not found:
        return fence
    if not fence:
        return found[1]
    return "" if found[1].startswith(fence) and not found[2] else fence


def _block_ids(lines: list[str], *, prose: bool) -> list[int]:
    # Numbers the paragraph, list item, table row, or heading that holds each line.
    ids: list[int] = []
    current = depth = 0
    closed = True
    fence = ""
    fields = _front_matter(lines)
    for index, line in enumerate(lines):
        bare = _QUOTE.sub("", line)
        quotes = line[: len(line) - len(bare)].count(">")
        # A fence inside a quote ends with the quote.
        opened = fence if quotes >= depth else ""
        fence = _fence_after(bare, opened)
        alone = (
            not prose
            or bool(opened or fence)
            or index < fields
            or _ALONE.match(bare) is not None
            or "|" in _CODE_SPAN.sub("", bare)
        )
        if alone or closed or quotes != depth or _ITEM.match(bare):
            current += 1
        ids.append(current)
        closed = alone
        depth = quotes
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
            self._ids = _block_ids(lines, prose=_is_prose(name))
            self._dated = {
                block
                for block, line in zip(self._ids, lines, strict=True)
                if any(marker in line for marker in markers)
            }

    def excuses(self, first: int, last: int) -> bool:
        # True when each block that the match touches carries a marker.
        return bool(self._ids) and set(self._ids[first : last + 1]) <= self._dated
