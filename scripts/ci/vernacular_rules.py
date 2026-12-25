#!/usr/bin/env python3
"""Decide which prose-lint findings on changed lines the vernacular gate reports.

Issue #8342. ``prose_lint.py`` of the ``technical-writing`` skill is the one
scanner, and the voice rule it reads is the one word list. This module imports
that scanner and keeps the findings that a change touched. It then drops matches
that name a thing instead of dressing up a claim, such as "underscore" for the
``_`` character. ``evals/vernacular-gate`` scores those drops.

Stricter/looser/different than canonical: the gate is looser than ``prose_lint.py``.
A person reads each skill finding, but nobody adjudicates a red check, so a literal
use must not fail one. Dash findings are never dropped, because ``universal.md``
bans the character itself. A fence that never closes hides the lines after it. The gate
prints a notice for them and does not fail, because the fault is not in the prose.

Stdlib only: CI runs it with a bare ``python3``.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
_LINTER_FOLDER = Path("src/claude/skills/technical-writing/scripts")
_VOICE_RULE = Path("src/claude/rules/voice.md")

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
EXIT_AUTH = 4

WORD_KIND = "banned_word"
FENCE_KIND = "unterminated_fence"

# Four or more single words in a row, each split by a comma. A list starts the line or
# follows a mark such as a colon. A run after a word, as in "a fast, robust, simple", or
# after a clause, as in "it works, robust, simple", is prose.
_WORD_RUN = re.compile(r"(?:^|[^\w\s,],?)\s*([\w-]+(?:, [\w-]+){3,})")
# A token with this many hyphenated parts is a slug or a file name.
_SLUG_PARTS = 4


class VernacularError(Exception):
    """The scan or the poster cannot go on. ``code`` is the process exit code."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _load_linter() -> ModuleType:
    folder = str(ROOT / _LINTER_FOLDER)
    if folder not in sys.path:
        sys.path.append(folder)
    return importlib.import_module("prose_lint")


_linter = _load_linter()


class Tell(NamedTuple):
    """One finding to report. ``anchor`` is the changed line a comment goes on."""

    line: int
    column: int
    kind: str
    match: str
    note: str
    anchor: int


class _Context(NamedTuple):
    """The text around one finding, for the literal-use rules."""

    line: str
    start: int
    match: str


def load_banned_words(root: Path = ROOT) -> set[str]:
    """Read the word list from the voice rule.

    Args:
        root: The checkout to read the rule from.

    Returns:
        The banned words.

    Raises:
        VernacularError: Exit 2 when the rule is unreadable or lists no words.
    """
    path = root / _VOICE_RULE
    try:
        words: set[str] = _linter.parse_banned_words(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as exc:
        message = f"cannot read {path}: {exc}"
        raise VernacularError(EXIT_CONFIG, message) from exc
    if not words:
        raise VernacularError(EXIT_CONFIG, f"{path} has no 'Banned Vocabulary' words")
    return words


def source_lines(text: str) -> list[str]:
    """Split *text* the way the scanner numbers its lines.

    ``str.splitlines`` also splits on characters such as U+2028, which the scanner does
    not. ``test_lines_are_numbered_as_the_scanner_numbers_them`` fails when the two differ.

    Returns:
        The lines, with no empty line for a final line break.
    """
    lines = re.split(r"\r\n|\n|\r", text)
    return lines[:-1] if not lines[-1] else lines


def _is_character_name(ctx: _Context) -> bool:
    # "underscore" is the character unless one of these words follows it. A verb with a
    # bare noun after it, as in "results underscore importance", is a known miss.
    if "underscore" not in ctx.match.lower():
        return False
    rest = ctx.line[ctx.start + len(ctx.match) :]
    verb = r"\s+(?:an?|the|how|why|what|that|this|these|its|our|their)\b"
    return re.match(verb, rest) is None


def _is_quoted(ctx: _Context) -> bool:
    # The match sits between double quotes on its line.
    before, after = ctx.line[: ctx.start], ctx.line[ctx.start + 1 :]
    if before.count("\u201c") > before.count("\u201d"):
        return "\u201d" in after
    # A mark after a digit is an inch sign.
    straight = re.compile(r'(?<!\d)"')
    return len(straight.findall(before)) % 2 == 1 and '"' in after


def _is_word_list(ctx: _Context) -> bool:
    return any(run.start(1) <= ctx.start < run.end() for run in _WORD_RUN.finditer(ctx.line))


def _is_slug(ctx: _Context) -> bool:
    return len(ctx.match.split("-")) >= _SLUG_PARTS


def _is_term_of_art(ctx: _Context) -> bool:
    # A fixed term from architecture or statistics, where a synonym changes the meaning.
    if ctx.match.lower() != "significant":
        return False
    head = ctx.line[: ctx.start].lower()
    tail = ctx.line[ctx.start + len(ctx.match) :].lower()
    return bool(
        re.search(r"(?:architecturally|statistically)[\s*_]+$", head)
        or re.match(r"\s+(?:figures?|digits?|bits?|mcnemar)\b", tail)
    )


def _is_proper_name(ctx: _Context) -> bool:
    # A capitalized compound, such as "Distractor-Robust Prompting", names one method.
    parts = ctx.match.split("-")
    return len(parts) > 1 and all(part[:1].isupper() for part in parts)


_LITERAL_RULES: dict[str, tuple[Callable[[_Context], bool], ...]] = {
    WORD_KIND: (
        _is_character_name,
        _is_quoted,
        _is_word_list,
        _is_slug,
        _is_term_of_art,
        _is_proper_name,
    ),
    "contrast_framing": (_is_quoted,),
    "trailing_offer": (_is_quoted,),
}


def _is_literal(kind: str, ctx: _Context) -> bool:
    return any(rule(ctx) for rule in _LITERAL_RULES.get(kind, ()))


def find_tells(text: str, changed: set[int], banned: set[str]) -> list[Tell]:
    """Find the tells in *text* that touch a changed line.

    Args:
        text: The whole file, so fences and wrapped sentences read correctly.
        changed: The 1-based numbers of the changed lines.
        banned: The words from :func:`load_banned_words`.

    Returns:
        The tells, in file order.
    """
    lines = source_lines(text)
    tells: list[Tell] = []
    for found in _linter.scan_prose(text, banned).findings:
        last = found.end_line or found.line
        touched = [number for number in range(found.line, last + 1) if number in changed]
        counts = found.severity == _linter.HIGH and found.kind != FENCE_KIND
        ctx = _Context(lines[found.line - 1], found.column - 1, found.match)
        if touched and counts and not _is_literal(found.kind, ctx):
            tells.append(
                Tell(found.line, found.column, found.kind, found.match, found.note, touched[0])
            )
    return tells


def open_fence_line(text: str) -> int | None:
    """Find a code fence that never closes. The scanner reads nothing after it.

    Returns:
        The 1-based line the fence opens on, or None.
    """
    opened: int | None = _linter.scan_prose(text, set()).unterminated_fence_line
    return opened
