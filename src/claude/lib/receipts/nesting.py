"""Find where a ``$(...)`` ends. Quotes and here-documents inside it have their own rules."""

from __future__ import annotations

import re

_HEREDOC = r"<<-?[ \t]{0,8}(?:(['\"])([^'\"\n]{1,60})\1|\\?([A-Za-z_][\w.-]{0,60}))"
HEREDOC_OPEN = re.compile(_HEREDOC)
_PLAIN = re.compile(rf"\\.|'[^']*'?|\$?\(|[)\"\n]|<<<|{_HEREDOC}|(?<![^\s;&|(])#[^\n]*", re.DOTALL)
_IN_QUOTES = re.compile(r"\\.|\$\(|\"", re.DOTALL)


# The end of the here-document that starts at ``start``, and the place after its last line.
def heredoc_end(text: str, start: int, marker: str) -> tuple[int, int] | None:
    end = re.compile(rf"^[^\S\n]*{re.escape(marker)}[^\S\n]*$", re.MULTILINE).search(text, start)
    return (end.start(), min(end.end() + 1, len(text))) if end else None


def _after_heredocs(text: str, start: int, markers: list[str]) -> int:
    for marker in markers:
        found = heredoc_end(text, start, marker)
        start = found[1] if found else len(text)
    return start


# The place of the ``)`` that ends the substitution whose text starts at ``start``, or the end
# of the text when nothing ends it.
def substitution_end(text: str, start: int) -> int:
    ends, markers = [")"], list[str]()
    while found := (_IN_QUOTES if ends[-1] == '"' else _PLAIN).search(text, start):
        mark, start = found.group(), found.end()
        if mark == ends[-1]:
            ends.pop()
            if not ends:
                return found.start()
        elif mark in {"(", "$(", '"'}:
            ends.append('"' if mark == '"' else ")")
        elif mark == "\n":
            start, markers = _after_heredocs(text, start, markers), []
        elif opened := HEREDOC_OPEN.fullmatch(mark):
            markers.append(opened.group(2) or opened.group(3))
    return len(text)


# The place of the double quote that ends the word part whose text starts at ``start``, and the
# text of each substitution in it.
def quoted_end(text: str, start: int) -> tuple[int, list[str]]:
    bodies: list[str] = []
    while found := _IN_QUOTES.search(text, start):
        start = found.end()
        if found.group() == '"':
            return found.start(), bodies
        if found.group() == "$(":
            end = substitution_end(text, start)
            bodies.append(text[start:end])
            start = end + 1
    return len(text), bodies
