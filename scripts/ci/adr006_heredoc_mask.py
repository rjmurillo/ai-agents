"""Blank quoted heredoc bodies for the ADR-006 run-block scanner.

The scanner may hide a line only when bash treats it as data. This module therefore
reads a short, plain part of the bash grammar, and stops at the first thing outside it.
All text from there on stays visible. A list of the shapes to refuse would miss some, and
each miss would hide live code (issue #8547).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import NamedTuple

# ``$name``, ``$?``, and ``${name}`` with a plain operator. A quote, a brace, or a
# substitution inside ``${ }`` is not on the list.
_PARAMETER = r"""
    \$\w+ | \$[@*\#?!$-]
  | \$\{ [\#!]? (?:\w+|[@*]) (?:\[(?:\w+|[@*])\])?
      (?: (?: :?[-=+?] | %%? | \#\#? | //? | : | \^\^? | ,,? ) (?:[\w\ .,:/*+=@%-]|\$\w++)*+ )? \}
  | \$\{\{ (?:[^{}'"\n]|'[^'{}\n]*')* \}\}
"""
_ARITHMETIC = r"\(\((?:[\w\ +*/%=!<>?:,&|~^-]|\$\w++|\$\{\w+\})*+\)\)"

_COMMAND = re.compile(
    rf"""
    (?P<blank>[ \t]+)
  | (?P<newline>(?<![^ \t\n])\\\n | \n)
  | (?P<comment>(?<![^ \t\n])\#[^\n]*)
  | (?P<heredoc><<(?P<tabs>-?)[ \t]*
        (?: '(?P<single>[\w.-]+)' | "(?P<double>[\w.-]+)" | \\(?P<escaped>\w+) | (?P<bare>\w+) )
        (?=[ \t\n;|&<>()]|\Z))
  | (?P<string>'[^']*')
  | (?P<quote>")
  | (?P<open>\$?\((?!\())
  | (?P<close>\))
  | (?P<word>(?: (?!=~|[@?*+!]\() [\w./:,+@%~^!?*={{}}-] | (?<=[\w./:-])\# )+)
  | (?P<other>{_PARAMETER}
      | \$?{_ARITHMETIC} | \$(?=[ \t\n]|\Z)
      | \\[!-~]
      | <<<(?!<) | <(?!<) | [;&|>]
      | (?<![^ \t\n])\[\[?(?=[ \t]) | \[[\w^!.:/-]+\] | \]\]?(?![^ \t\n;&|)]) )
    """,
    re.VERBOSE,
)
_STRING = re.compile(
    rf"""
    (?P<quote>")
  | (?P<open>\$\((?!\())
  | (?P<other>[^"\\$`]+ | \\[\s\S] | {_PARAMETER} | \${_ARITHMETIC} | \$(?=[ "./:,;|)]))
    """,
    re.VERBOSE,
)


class _Heredoc(NamedTuple):
    delimiter: str
    strips_tabs: bool
    quoted: bool
    depth: int


def _read_heredoc(token: re.Match[str], depth: int) -> _Heredoc:
    quoted = token["single"] or token["double"] or token["escaped"]
    return _Heredoc(quoted or token["bare"], bool(token["tabs"]), bool(quoted), depth)


def _body_end(lines: Sequence[str], start: int, heredoc: _Heredoc) -> int | None:
    """Return the index of the terminator, or None when it is absent or in doubt.

    Two lines put it in doubt. ``EOF)`` can end a body inside ``$( )``. A backslash at the
    end of a line that bash expands joins the next line to it.
    """
    for index in range(start, len(lines)):
        line = lines[index].lstrip("\t") if heredoc.strips_tabs else lines[index]
        if line == heredoc.delimiter:
            return index
        if heredoc.depth and line.lstrip("\t").startswith(heredoc.delimiter) and ")" in line:
            return None
        if line.endswith("\\") and not heredoc.quoted:
            return None
    return None


def _quoted_bodies(lines: Sequence[str]) -> list[range]:
    """Return the line ranges of the quoted heredoc bodies that are certain."""
    text = "\n".join(lines)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)
    bodies: list[range] = []
    pending: list[_Heredoc] = []
    stack: list[str] = []  # The open ``(`` and ``"``, outermost first.
    position = row = 0
    while position < len(text):
        in_string = bool(stack) and stack[-1] == '"'
        token = (_STRING if in_string else _COMMAND).match(text, position)
        if token is None:
            return bodies
        kind = token.lastgroup
        position = token.end()
        if kind == "heredoc":
            pending.append(_read_heredoc(token, len(stack)))
        elif kind == "open":
            stack.append("(")
        elif kind == "quote":
            stack.pop() if in_string else stack.append('"')
        elif kind == "close" and stack:
            stack.pop()
        elif kind == "word" and stack and re.search(r"\bcase\b", token[0]):
            return bodies  # The ``)`` of a pattern does not close the ``(``.
        row += token[0].count("\n")
        if any(heredoc.depth > len(stack) for heredoc in pending):  # ``$(cat <<'A')``
            return bodies
        if not pending or token[0] == "\\\n" or "\n" not in token[0]:
            continue
        if token[0] != "\n" or any(heredoc.depth != len(stack) for heredoc in pending):
            return bodies
        for heredoc in pending:
            end = _body_end(lines, row, heredoc)
            if end is None:
                return bodies
            if heredoc.quoted:
                bodies.append(range(row, end))
            row = end + 1
        pending = []
        position = starts[row]
    return [] if stack else bodies


def mask_quoted_heredocs(lines: Sequence[str]) -> list[str]:
    """Blank the body of every quoted heredoc, keeping its delimiters.

    A quoted delimiter disables all expansion, so the body is data the shell
    copies verbatim, not shell source. Counting it as code overstates the block
    and scanning it for keywords produces false positives: the remediation
    comment in ``investigation-claim-backstop.yml`` ends "See ADR-034 for
    details", and that ``for`` alone marked a static comment as shell logic.

    An unquoted delimiter still expands, so those bodies are left alone.

    Text stays visible from the first line that is not plain: a backtick, ``$'a'``, a quote
    inside ``${ }``, ``=~``, ``case`` inside ``$( )``, a shift, or a heredoc with no certain
    end. A quote that is still open at the block end hides nothing at all.
    """
    margin = min((len(line) - len(line.lstrip(" ")) for line in lines if line.strip()), default=0)
    masked = list(lines)
    for body in _quoted_bodies([line[margin:] for line in lines]):
        masked[body.start : body.stop] = [""] * len(body)
    return masked
