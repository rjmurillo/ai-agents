"""Find where a ``$(...)`` ends. Quotes and here-documents inside it have their own rules."""

from __future__ import annotations

import re
from bisect import bisect_left
from functools import lru_cache

_HEREDOC = r"<<-?[ \t]{0,8}(?:(['\"])([^'\"\n]{1,60})\1|\\?([A-Za-z_][\w.-]{0,60}))"
HEREDOC_OPEN = re.compile(_HEREDOC)
_TABS = "\n"  # Starts the marker of ``<<-``. No other marker can hold it.
_PLAIN = re.compile(rf"\\.|'[^']*'?|\$?\(|[)\"\n]|<<<|{_HEREDOC}|(?<![^\s;&|(])#[^\n]*", re.DOTALL)
_IN_QUOTES = re.compile(r"\\.|\$\(|\"", re.DOTALL)


# The place of each line, and the place after it, by the text of the line. With ``closer``, the
# text ends before it. One scan serves all marks, because a command can open thousands of them.
# Bash ignores tabs before the marker of ``<<-``, but never spaces.
@lru_cache(maxsize=8)
def _line_places(text: str, closer: str, *, tabs: bool) -> dict[str, list[tuple[int, int]]]:
    places: dict[str, list[tuple[int, int]]] = {}
    start = 0
    for line in text.split("\n"):
        name = line.split(closer, 1)[0] if closer else line
        cut = name != line
        after = len(name) if cut else len(line) + 1
        key = name.lstrip("\t") if tabs else name
        places.setdefault(key, []).append((start, min(start + after, len(text))))
        start += len(line) + 1
    return places


# The marker that ends the here-document that ``opened`` starts.
def heredoc_marker(opened: re.Match[str]) -> str:
    tabs = _TABS if opened.group().startswith("<<-") else ""
    return tabs + (opened.group(2) or opened.group(3))


# The end of the here-document that starts at ``start``, and the place after its last line. Bash
# also takes a last line such as ``EOF)`` inside ``$(...)``, where ``closer`` follows the marker.
def heredoc_end(text: str, start: int, marker: str, closer: str = "") -> tuple[int, int] | None:
    tabs = marker.startswith(_TABS)
    places = _line_places(text, closer, tabs=tabs).get(marker.removeprefix(_TABS))
    place = bisect_left(places, (start, 0)) if places else 0
    return places[place] if places and place < len(places) else None


# A here-document without an end is read as commands, so that no later command gets lost.
def _after_heredocs(text: str, start: int, markers: list[str]) -> int:
    for marker in markers:
        found = heredoc_end(text, start, marker, ")")
        start = found[1] if found else start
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
            markers.append(heredoc_marker(opened))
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
