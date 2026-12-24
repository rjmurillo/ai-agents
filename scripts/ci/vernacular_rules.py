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
bans the character itself.

Stdlib only: CI runs it with a bare ``python3``.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]
_LINTER = Path("src/claude/skills/technical-writing/scripts/prose_lint.py")
_VOICE_RULE = Path("src/claude/rules/voice.md")

DASH_KINDS = frozenset({"em_dash", "en_dash"})
WORD_KIND = "banned_word"
FENCE_KIND = "unterminated_fence"

# A line that names this many banned words is a list of them, not prose.
_WORD_LIST_MIN = 3
# Four or more single words in a row, each split by a comma.
_WORD_RUN = re.compile(r"\b[\w-]+(?:, [\w-]+){3,}")
# A token with this many hyphenated parts is a slug or a file name.
_SLUG_PARTS = 4


def _load_linter() -> ModuleType:
    """Import the skill's scanner by path; it is not an installed package."""
    path = ROOT / _LINTER
    spec = importlib.util.spec_from_file_location("vernacular_prose_lint", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve annotations through it
    spec.loader.exec_module(module)
    return module


_linter = _load_linter()


@dataclass(frozen=True)
class Tell:
    """One finding to report. ``anchor`` is the changed line a comment goes on."""

    line: int
    column: int
    kind: str
    match: str
    note: str
    anchor: int


@dataclass(frozen=True)
class _Context:
    """The text around one finding, for the literal-use rules."""

    line: str
    start: int
    match: str
    banned: set[str]


def load_banned_words(root: Path = ROOT) -> set[str]:
    """Return the voice rule's banned words. Raise ``ValueError`` when there are none."""
    path = root / _VOICE_RULE
    words: set[str] = _linter.parse_banned_words(path.read_text(encoding="utf-8-sig"))
    if not words:
        raise ValueError(f"{path} has no 'Banned Vocabulary' words")
    return words


def source_lines(text: str) -> list[str]:
    """Split *text* the way the scanner numbers its lines."""
    lines: list[str] = _linter._source_lines(text)
    return lines


def _is_character_name(ctx: _Context) -> bool:
    """ "underscore" is the character unless an object follows it as a verb's would."""
    if "underscore" not in ctx.match.lower():
        return False
    rest = ctx.line[ctx.start + len(ctx.match) :]
    return re.match(r"\s+(?:the|how|why|that|this|these|its|our|their)\b", rest) is None


def _is_quoted(ctx: _Context) -> bool:
    """The match sits between double quotes on its line."""
    before, after = ctx.line[: ctx.start], ctx.line[ctx.start + 1 :]
    if before.count("\u201c") > before.count("\u201d"):
        return True
    return before.count('"') % 2 == 1 and '"' in after


def _is_word_list(ctx: _Context) -> bool:
    """The line lists banned words, or the match is an item in a run of single words."""
    words = {word.lower() for word in re.findall(r"[A-Za-z]+", ctx.line)}
    if len(words & ctx.banned) >= _WORD_LIST_MIN:
        return True
    return any(run.start() <= ctx.start < run.end() for run in _WORD_RUN.finditer(ctx.line))


def _is_slug(ctx: _Context) -> bool:
    return len(ctx.match.split("-")) >= _SLUG_PARTS


def _is_term_of_art(ctx: _Context) -> bool:
    """A fixed term from architecture or statistics, where a synonym changes the meaning."""
    if ctx.match.lower() != "significant":
        return False
    head = ctx.line[: ctx.start].lower()
    tail = ctx.line[ctx.start + len(ctx.match) :].lower()
    return bool(
        re.search(r"(?:architecturally|statistically)[\s*_]+$", head)
        or re.match(r"\s+(?:figures?|digits?|bits?|mcnemar)\b", tail)
    )


def _is_proper_name(ctx: _Context) -> bool:
    """A capitalized compound, such as "Distractor-Robust Prompting", names one method."""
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


def _last_line(lines: list[str], line: int, column: int, match: str) -> int:
    """Return the line a finding ends on; the scanner reports only where it starts."""
    seen = " ".join(lines[line - 1][column - 1 :].split())
    last = line
    while len(seen) < len(match) and last < len(lines):
        seen = f"{seen} {' '.join(lines[last].split())}"
        last += 1
    return last


def find_tells(text: str, changed: set[int], banned: set[str]) -> list[Tell]:
    """Return the tells in *text* that touch a line in *changed*."""
    lines = source_lines(text)
    tells: list[Tell] = []
    for found in _linter.scan_prose(text, banned).findings:
        if found.severity != _linter.HIGH or found.kind == FENCE_KIND:
            continue
        last = _last_line(lines, found.line, found.column, found.match)
        touched = [number for number in range(found.line, last + 1) if number in changed]
        if not touched:
            continue
        line, start = lines[found.line - 1], found.column - 1
        ctx = _Context(line, start, found.match, banned)
        if any(rule(ctx) for rule in _LITERAL_RULES.get(found.kind, ())):
            continue
        tells.append(
            Tell(found.line, found.column, found.kind, found.match, found.note, touched[0])
        )
    return tells


def unscanned_lines(text: str, changed: set[int]) -> tuple[int | None, int]:
    """Return the line of a fence that never closes and the changed lines it hides."""
    opened: int | None = _linter.scan_prose(text, set()).unterminated_fence_line
    if opened is None:
        return None, 0
    return opened, sum(1 for number in changed if number > opened)
