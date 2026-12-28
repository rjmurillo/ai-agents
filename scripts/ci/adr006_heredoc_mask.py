"""Blank quoted heredoc bodies for the ADR-006 run-block scanner.

The Bash lexer of the ``security-scan`` skill decides what opens a heredoc. This module
decides which lines are its body, and shows the text when it cannot tell.
"""

from __future__ import annotations

import importlib
import re
import sys
from collections import deque
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

_LEXER_FOLDER = (
    Path(__file__).resolve().parents[2] / "src" / "claude" / "skills" / "security-scan" / "scripts"
)


def _load_lexer(name: str) -> ModuleType:
    """Import a Bash lexer module of the ``security-scan`` skill, which is stdlib only."""
    folder = str(_LEXER_FOLDER)
    if folder not in sys.path:
        sys.path.append(folder)
    return importlib.import_module(name)


_lexer = _load_lexer("scan_bash_lexer")
_heredoc = _load_lexer("scan_bash_heredoc")

# Bash honours single quotes in the pattern of ``"${v%'"'}"``. The lexer reads them as
# literal text there and would take the ``"`` between them for a closing quote.
# An escaped quote (``${v//\\'/}``) is already literal to both, so it is not an opener.
_PATTERN_EXPANSION = re.compile(r"""\$\{[\w@*]+[%#/](?:\\.|'[^']*'|[^'"}\\])*\}""")
_SINGLE_QUOTED = re.compile(r"'[^']*'")

# A heredoc operator, but not a ``<<<`` here-string.
_OPENER = re.compile(r"(?<!<)<<(?!<)")

# An escaped space joins the ``#`` to the word before it. The lexer reads a comment there
# and misses a quote that opens after it.
_ESCAPED_SPACE_HASH = re.compile(r"\\\s#")

# The lexer can miss a ``case`` after one of these words. It then takes the ``)`` of the
# first pattern for the end of the ``$(`` around it.
_CASE_AFTER_KEYWORD = re.compile(
    r"\b(?:if|while|until|then|do|else|elif|time(?:\s+-p)?|coproc)\s+case\s"
)

# Inside backticks the lexer reads a comment joined to a ``)`` past the closing backtick.
# Its lexed line then ends at that ``)``.
_COMMENT_AFTER_PAREN = re.compile(r"\)#.*`")

# Bash reads ``$$`` as the process ID, and what follows as a plain quote, brace, or paren.
# The lexer takes the second ``$`` for the start of ``$'``, ``${``, or ``$(``.
_TEXT_AFTER_PROCESS_ID = re.compile(r"\$\$['{(]")

# Bash splits words at spaces and tabs only. The lexer also splits at a no-break space.
_ODD_SPACE = re.compile(r"[^\S \t]")

# What can follow the delimiter word of a heredoc. Anything else is more of the word.
_WORD_ENDS = " \t;|&<>()`"

# Lexer modes that a heredoc body can start inside: ``(`` and ``case``. Any other mode
# (a quote, a substitution, arithmetic) must close before the shell reads the body.
_BODY_MODES = frozenset({_lexer._MODE_GROUP, _lexer._MODE_CASE})

_ARITH_MODES = frozenset({_lexer._MODE_CMD_ARITH, _lexer._MODE_ARITH})


class _Openers(deque[Any]):
    """Heredocs the lexer found, each paired with its nesting depth in ``stack``."""

    def __init__(self, stack: list[str]) -> None:
        super().__init__()
        self._stack = stack
        self.in_backticks = False

    def append(self, heredoc: object) -> None:
        super().append((heredoc, len(self._stack)))
        # Read now: backticks that close on the same line are gone from ``stack`` later.
        self.in_backticks |= _lexer._MODE_TICK in self._stack


def _opens_expansion(before: str, stack: Sequence[str]) -> bool:
    """True when a ``${`` after ``before`` is live, not text in a string or a comment."""
    outside, inside = list(stack), list(stack)
    _lexer._lex_line(before, outside, deque())
    _lexer._lex_line(before + "${", inside, deque())
    return len(inside) > len(outside)


def _hide_pattern_quotes(line: str, stack: Sequence[str]) -> str:
    """Replace the quoted text in ``${v%'"'}`` patterns, keeping the line length.

    ``stack`` is the lexer state before ``line``.
    """
    start = 0
    while match := _PATTERN_EXPANSION.search(line, start):
        start = match.start() + len("${")
        if _opens_expansion(line[: match.start()], stack):
            hidden = _SINGLE_QUOTED.sub(lambda quoted: "_" * len(quoted[0]), match[0])
            line = line[: match.start()] + hidden + line[match.end() :]
            start = match.end()
    return line


def _continues(line: str, lexed: str) -> bool:
    """True when ``line`` ends in a live backslash, so the command goes on.

    The lexer drops a comment that runs to the line end, so a shorter ``lexed``
    means the backslash sits in one and joins nothing.
    """
    trailing = len(line) - len(line.rstrip("\\"))
    return trailing % 2 == 1 and len(lexed) == len(line)


def _has_unread_opener(line: str, stack: Sequence[str]) -> bool:
    """True when the lexer cannot read the delimiter of an opener, as in ``<<$'EOF'``.

    ``stack`` is the lexer state before ``line``. A ``<<`` in a comment, in a string, or
    in arithmetic opens nothing.
    """
    for opener in _OPENER.finditer(line):
        if _heredoc._HEREDOC_RE.match(line, opener.start()):
            continue
        before = line[: opener.start()]
        modes = list(stack)
        in_comment = len(_lexer._lex_line(before, modes, deque())) < len(before)
        if not in_comment and (not modes or modes[-1] in _lexer._SHELL_TEXT_MODES):
            return True
    return False


def _has_unclear_delimiter(line: str) -> bool:
    """True when the lexer would look for the wrong terminator.

    It reads only the first piece of ``<<'END-'OF``, and it keeps the backslash that
    bash drops from ``<<"a\\$b"``.
    """
    return any(
        line[match.end() : match.end() + 1] not in _WORD_ENDS or "\\" in (match["double"] or "")
        for match in _heredoc._HEREDOC_RE.finditer(line)
    )


def _may_end_early(line: str, delimiter: str) -> bool:
    """True for a body line such as ``EOF)``, which ends a body inside ``$( )``.

    Bash runs what follows it, so a later exact ``EOF`` is not the end of this body.
    """
    text = line.lstrip("\t")
    return text.startswith(delimiter) and ")" in text


def _is_misread(line: str, lexed: str, joined: bool) -> bool:
    """True when the lexer is known to read ``line`` in another way than bash.

    ``lexed`` is ``line`` without its comments and strings. ``joined`` says that the
    line before ends in a live backslash.
    """
    return bool(
        (joined and line.startswith("#"))
        or _ESCAPED_SPACE_HASH.search(line)
        or _TEXT_AFTER_PROCESS_ID.search(line)
        or (lexed.endswith(")") and _COMMENT_AFTER_PAREN.search(line))
        or _CASE_AFTER_KEYWORD.search(lexed)
        or _ODD_SPACE.search(lexed)
    )


def _is_unclear(line: str, stack: Sequence[str], pending: _Openers) -> bool:
    """True when the scanner cannot tell where the bodies opened so far end."""
    # A quoted ``${`` still open here is most likely a quote the lexer misread.
    if _lexer._MODE_DQ_PARAM in stack:
        return True
    # Bash also reads ``((`` and ``$((`` as two subshells, and then a ``<<`` opens a heredoc.
    if _OPENER.search(line) and not _ARITH_MODES.isdisjoint(stack):
        return True
    # Any backtick in the body would end the substitution, and the body with it.
    return bool(pending) and (pending.in_backticks or _has_unclear_delimiter(line))


def _body_follows(line: str, lexed: str, stack: Sequence[str], pending: _Openers) -> bool:
    """True when the next line is the first body line of a heredoc in ``pending``."""
    if not pending or _continues(line, lexed):
        return False
    opened_inside = stack[pending[0][1] :]
    return _BODY_MODES.issuperset(opened_inside)


def _body_end(
    text: Sequence[str],
    start: int,
    heredoc: Any,  # noqa: ANN401 - the lexer module is loaded by path, so it is untyped here
    stack: Sequence[str],
) -> int | None:
    """Return the index of the terminator line, or None when the end is in doubt."""
    in_substitution = _lexer._MODE_SUB in stack
    for index in range(start, len(text)):
        if _heredoc.is_terminator(text[index], heredoc):
            return index
        if in_substitution and _may_end_early(text[index], heredoc.delimiter):
            return None
    return None


def mask_quoted_heredocs(lines: Sequence[str]) -> list[str]:
    """Blank the body of every quoted heredoc, keeping its delimiters.

    A quoted delimiter disables all expansion, so the body is data the shell
    copies verbatim, not shell source. Counting it as code overstates the block
    and scanning it for keywords produces false positives: the remediation
    comment in ``investigation-claim-backstop.yml`` ends "See ADR-034 for
    details", and that ``for`` alone marked a static comment as shell logic.

    An unquoted delimiter still expands, so those bodies are left alone.

    The lexer decides what opens a heredoc. A ``<<'EOF'`` in a comment, in a
    quoted string, in an unquoted heredoc body, or in a ``<<<`` here-string opens
    nothing. Reading one as an opener blanked the live code after it and passed
    the block (issue #8547).

    Text stays visible when the scanner cannot tell where a body starts or ends: no
    terminator line follows, a body line may end it early, the delimiter is not a
    plain word, the opener sits in backticks or after an open ``((`` or ``$((``, a quoted
    ``${`` spans lines, or a quote is still open at the block end. The same holds for text
    that the lexer misreads: ``a\\ #b``, ``if case``, ``a[1<<2]=3``, ``$[1<<2]``,
    ``$$'a'``, ``$${a``, a no-break space outside quotes, and a comment joined to a ``)`` inside
    backticks.
    """
    masked = list(lines)
    margin = min((len(line) - len(line.lstrip(" ")) for line in lines if line.strip()), default=0)
    text = [line[margin:] for line in lines]
    stack: list[str] = []
    pending = _Openers(stack)
    index = 0
    joined = False
    while index < len(text):
        line = _hide_pattern_quotes(text[index], stack)
        unread = _has_unread_opener(line, stack)
        lexed = _lexer._lex_line(line, stack, pending)
        index += 1
        if unread or _is_misread(line, lexed, joined) or _is_unclear(line, stack, pending):
            return masked
        joined = _continues(line, lexed)
        if not _body_follows(line, lexed, stack, pending):
            continue
        while pending:
            heredoc, _depth = pending.popleft()
            end = _body_end(text, index, heredoc, stack)
            if end is None:
                return masked
            if heredoc.inert:
                masked[index:end] = [""] * (end - index)
            index = end + 1
    return list(lines) if stack else masked
