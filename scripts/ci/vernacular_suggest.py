#!/usr/bin/env python3
"""Build the replacement text for a line the vernacular gate reported.

Issue #8342. A dash and a stock word have a mechanical replacement. A sentence
shape, such as a contrast frame, needs a rewrite, so it gets no suggestion. Neither
does a dash whose replacement could break the Markdown around it. A replacement is a
starting point: the voice rule asks for the specific fact.

Stdlib only: CI runs it with a bare ``python3``.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

EM_DASH = "\u2014"
EN_DASH = "\u2013"

# A plain word for each banned word that has one. `landscape` and `tapestry` have
# none that fits most sentences.
PLAIN_WORDS = {
    "crucial": "important",
    "delve": "look",
    "foster": "encourage",
    "fundamental": "basic",
    "furthermore": "also",
    "intricate": "complex",
    "multifaceted": "complex",
    "pivotal": "important",
    "robust": "reliable",
    "showcase": "show",
    "significant": "major",
    "underscore": "stress",
    "vibrant": "lively",
}

_ARTICLE = re.compile(r"\b(an?)( +)$", re.IGNORECASE)
# A label that a colon can end: a heading, or one bold, code, or link span that opens an item.
_SPAN = r"(?:\*\*[^*]+\*\*|`[^`]+`|\[[^]]+\]\S*)"
_LABEL = re.compile(rf"^\s*(?:#{{1,6}} [^.]*|(?:[-*+] |\d+\. |\| *)?{_SPAN})$")


def _is_fragile(line: str, index: int) -> bool:
    # A dash that opens the line, sits in a URL, or touches a closing mark or another dash.
    before, after = line[:index], line[index + 1 :]
    token = re.split(r"\s", before)[-1] + re.split(r"\s", after)[0]
    return (
        not before.strip(" >-*+#")
        or "://" in token
        or after[:1] in tuple("*_)]")
        or bool({before.rstrip()[-1:], after.lstrip()[:1]} & {EM_DASH, EN_DASH})
    )


def _replace_dash(line: str, index: int) -> str:
    before, after = line[:index].rstrip(), line[index + 1 :].lstrip()
    tight = (
        index > 0 and index + 1 < len(line) and not (line[index - 1] + line[index + 1]).isspace()
    )
    if line[index] == EN_DASH and tight and " " not in line[index - 1] + line[index + 1]:
        return f"{line[:index]}-{line[index + 1 :]}"
    if before.endswith("|") or after.startswith("|"):
        return f"{line[:index]}-{line[index + 1 :]}"
    if line[index] == EN_DASH and before[-1].isdigit() and after[:1].isdigit():
        return f"{before}-{after}"
    joiner = ":" if _LABEL.match(before) else ","
    return f"{before}{joiner} {after}".rstrip()


def _replace_word(line: str, index: int, word: str) -> str:
    plain = PLAIN_WORDS[word.lower()]
    head, tail = line[:index], line[index + len(word) :]
    article = _ARTICLE.search(head)
    if article:
        wanted = "an" if plain[0] in "aeiou" else "a"
        if article.group(1)[0].isupper():
            wanted = wanted.capitalize()
        head = f"{head[: article.start()]}{wanted}{article.group(2)}"
    if word.isupper():
        plain = plain.upper()
    elif word[0].isupper():
        plain = plain.capitalize()
    return head + plain + tail


def suggest_line(line: str, marks: Iterable[tuple[int, str]]) -> str | None:
    """Replace each mark in *line* that has a plain replacement.

    Args:
        line: The source line.
        marks: Each mark is a 1-based column and the text the gate matched there.

    Returns:
        The new line, or None when no mark has a replacement.
    """
    fixed = line
    for column, match in sorted(marks, reverse=True):
        index = column - 1
        if fixed[index : index + len(match)] != match:
            continue
        if match in {EM_DASH, EN_DASH}:
            fixed = fixed if _is_fragile(line, index) else _replace_dash(fixed, index)
        elif match.lower() in PLAIN_WORDS:
            fixed = _replace_word(fixed, index, match)
    return fixed if fixed != line else None
