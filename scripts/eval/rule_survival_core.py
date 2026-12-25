#!/usr/bin/env python3
"""Rules of the delete-the-rule check for `rule_survival.py` (issue #8469). No model call.

A gate that keeps a cut when the score does not fall is blind to a rule that no case exercises.
This module splits a skill into the rules a gate can cut, deletes one from a scratch copy, and
decides from the graded runs whether the corpus has a case that protects it.

Verdicts for one rule on one corpus:

    protected     a named case passes with the rule and falls when it is deleted
    unprotected   no case falls, so a level score says nothing about the rule
    unknown       a case has no score, or it fell but the runs are too few to call it
    not-run       nobody deleted this rule on this corpus

Only `protected` lets a gate cite a level score as evidence that a cut is safe.

Exit codes (AGENTS.md): this module has no entry point; `rule_survival.py` owns them.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from difficulty_audit_core import AuditError

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator, Mapping
    from pathlib import Path

#: The item that deletes the whole skill, and the pass that deletes nothing.
WHOLE_SKILL = "skill"
BASELINE = "baseline"
#: One-sided error rate for one rule, shared over the cases it is scored on.
ALPHA = 0.05
#: A fall with p above `ALPHA` is no protection after this many runs with and without the rule.
RESOLVE_RUNS = 6
#: A shorter line (a list marker, a table rule) can repeat by chance, so it is not a copy.
MIN_COPY_CHARS = 40
#: Case files that `build_root` in `evals/skills/run.py` leaves out, so no run can depend on them.
NOT_COPIED = frozenset({".json", ".jsonl", ".py", ".pyc"})

PROTECTED, UNPROTECTED, UNKNOWN, NOT_RUN = "protected", "unprotected", "unknown", "not-run"

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})(.*)$")


class Deletion(NamedTuple):
    """What one deletion removed from the scratch copy."""

    chars: int
    copies: int


class Tally(NamedTuple):
    """Graded runs of one case."""

    passes: int
    scored: int


class Verdict(TypedDict):
    """The result for one rule."""

    status: str
    reason: str
    protective_cases: list[str]
    confirm_cases: list[str]
    drop: float | None


def _slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def _body_start(lines: list[str]) -> int:
    if lines and lines[0].strip() == "---":
        for number, line in enumerate(lines[1:], start=1):
            if line.strip() == "---":
                return number + 1
        msg = "the frontmatter has no closing ---"
        raise AuditError(msg)
    return 0


def _outside_fences(lines: Iterable[str]) -> Iterator[tuple[int, str]]:
    """Leave out each code fence and the lines inside it.

    A fence closes only at the same marker, at least as long as the opening one, with no text.

    Yields:
        The index and the text of each other line.
    """
    opened = ""
    for index, line in enumerate(lines):
        fence = _FENCE.match(line)
        if not opened and fence:
            opened = fence[1]
        elif not opened:
            yield index, line
        elif fence and fence[1].startswith(opened) and not fence[2].strip():
            opened = ""


def _headings(lines: list[str], start: int) -> list[tuple[int, int, str]]:
    """Find (line, level, title) of each heading outside a code fence.

    Returns:
        The headings, in file order.

    """
    return [
        (start + index, len(match[1]), match[2])
        for index, line in _outside_fences(lines[start:])
        if (match := _HEADING.match(line))
    ]


def _intro_blocks(
    lines: list[str], start: int, end: int, titles: set[int]
) -> list[tuple[int, int]]:
    """Split the text before the first level 2 heading at blank lines and numbered items.

    Returns:
        The [start, end) line range of each block.

    """
    blocks, block = [], None
    for number in range(start, end + 1):
        line = lines[number] if number < end else ""
        new_rule = bool(re.match(r"\d+\.\s", line))
        if block is not None and (not line.strip() or new_rule or number in titles):
            blocks.append((block, number))
            block = None
        if block is None and line.strip() and number not in titles:
            block = number
    return blocks


def rule_items(text: str) -> dict[str, tuple[int, int]]:
    """Split a `SKILL.md` into the rules a gate can cut.

    A rule is one block before the first level 2 heading (`intro-1`, `intro-2`, and so on; each
    numbered always-on rule is one block), or one heading with its own text (its slug). A heading
    with no text of its own is not a rule. A `#` line in a code fence is not a heading.

    Returns:
        Rule id to its [start, end) line range, in file order.
    """
    lines = text.splitlines(keepends=True)
    start = _body_start(lines)
    heads = _headings(lines, start)
    first = next((n for n, level, _ in heads if level > 1), len(lines))
    titles = {n for n, level, _ in heads if level == 1}
    blocks = _intro_blocks(lines, start, first, titles)
    items = {f"intro-{n}": block for n, block in enumerate(blocks, start=1)}
    ends = [*(n for n, _, _ in heads[1:]), len(lines)][: len(heads)]
    for (number, level, title), end in zip(heads, ends, strict=True):
        if level == 1 or not "".join(lines[number + 1 : end]).strip():
            continue
        name = base = _slug(title) or "rule"
        repeat = 2
        while name in {*items, WHOLE_SKILL, BASELINE}:
            name, repeat = f"{base}-{repeat}", repeat + 1
        items[name] = (number, end)
    return items


def item_text(text: str, item: str) -> str:
    """Return the exact text of one rule.

    Raises:
        AuditError: The skill has no such rule.

    Returns:
        The text, heading included.

    """
    items = rule_items(text)
    if item not in items:
        msg = f"no rule {item!r}; the rules are: {', '.join(items)}"
        raise AuditError(msg)
    start, end = items[item]
    return "".join(text.splitlines(keepends=True)[start:end])


def _prose_lines(block: str) -> set[str]:
    prose = {line.strip() for _, line in _outside_fences(block.splitlines())}
    return {line for line in prose if len(line) >= MIN_COPY_CHARS}


def delete_rule(skill_dir: Path, item: str) -> Deletion:
    """Delete one rule from a scratch skill, and each exact copy of its lines in the skill.

    A control that still carries the rule elsewhere cannot show its effect, so a line repeated in
    a reference file goes too, unless another rule of `SKILL.md` holds it. A reworded copy is not
    found; the README states that limit.

    Returns:
        The size of the rule and the number of copied lines removed.
    """
    main = skill_dir / "SKILL.md"
    text = main.read_text(encoding="utf-8")
    block = item_text(text, item)
    start, end = rule_items(text)[item]
    lines = text.splitlines(keepends=True)
    kept = "".join(lines[:start] + lines[end:])
    main.write_text(kept, encoding="utf-8")
    # A line that another rule holds belongs to that rule too. Its case must not count for this one.
    wanted, copies = _prose_lines(block) - {line.strip() for line in kept.splitlines()}, 0
    for path in sorted(skill_dir.rglob("*.md")):
        before = path.read_text(encoding="utf-8").splitlines(keepends=True)
        after = [line for line in before if line.strip() not in wanted]
        if len(after) != len(before):
            copies += len(before) - len(after)
            path.write_text("".join(after), encoding="utf-8")
    return Deletion(len(block), copies)


def tree_digest(folder: Path, skip: Collection[str] = (), leave_out: str = "") -> str:
    """Hash the names and bytes of the files under `folder`.

    Args:
        folder: The directory to hash.
        skip: File suffixes to leave out.
        leave_out: One top-level directory to leave out.

    Returns:
        A SHA-256 hex digest.
    """
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        parts = path.relative_to(folder).parts
        if path.suffix in skip or "__pycache__" in parts or parts[0] == leave_out:
            continue
        data = path.read_bytes()
        digest.update(f"{'/'.join(parts)}\0{len(data)}\0".encode())
        digest.update(data)
    return digest.hexdigest()


def case_digest(folder: Path) -> str:
    """Hash the prompt and the graders of one case.

    Returns:
        A SHA-256 hex digest.

    """
    return tree_digest(folder, NOT_COPIED)


def text_digest(text: str) -> str:
    """Hash one text.

    Returns:
        A SHA-256 hex digest.
    """
    return hashlib.sha256(text.encode()).hexdigest()


def fall_p(base: Tally, cut: Tally) -> float:
    """One-sided Fisher exact p for "the case passes less often without the rule".

    Returns:
        The chance of `cut.passes` or fewer, given the pooled pass count.
    """
    total, passes = base.scored + cut.scored, base.passes + cut.passes
    low = max(0, passes - base.scored)
    ways = sum(
        math.comb(cut.scored, k) * math.comb(base.scored, passes - k)
        for k in range(low, cut.passes + 1)
    )
    return ways / math.comb(total, passes)


def judge(
    base: Mapping[str, Tally], cut: Mapping[str, Tally], scope: list[str], *, whole: bool = False
) -> Verdict:
    """Decide whether some case in `scope` protects the deleted rule.

    The verdict is per case, not on the mean. One protective case among `m` moves the mean by
    `1/m` at most, which is the noise floor of the mechanism probe, so a mean would hide it.

    Args:
        base: Runs per case with nothing deleted.
        cut: Runs per case with the rule deleted.
        scope: The cases that can protect a rule.
        whole: The empty `scope` was found by deleting the whole skill.

    Returns:
        The verdict.
    """
    if not scope:
        why = "no case falls when the whole skill is deleted" if whole else "no case can fall"
        return _verdict(UNPROTECTED, why)
    if not any(c in cut for c in scope):
        return _verdict(NOT_RUN, "the rule was not deleted on this corpus")
    blank = [c for c in scope if not (cut.get(c, Tally(0, 0)).scored and base[c].scored)]
    scored = [c for c in scope if c not in blank]
    rate = {c: (base[c].passes / base[c].scored, cut[c].passes / cut[c].scored) for c in scored}
    drop = round(sum(b - a for b, a in rate.values()) / len(scored), 4) if scored else None
    fell = [c for c in scored if rate[c][1] < rate[c][0]]
    clear = [c for c in fell if fall_p(base[c], cut[c]) <= ALPHA / len(scope)]
    if clear:
        return _verdict(PROTECTED, f"{len(clear)} case(s) fall", clear, drop=drop)
    # A fall between the two thresholds stays open: it is too large to call the rule unprotected.
    few = [
        c
        for c in fell
        if min(base[c].scored, cut[c].scored) < RESOLVE_RUNS or fall_p(base[c], cut[c]) <= ALPHA
    ]
    unsure = blank + few
    if unsure:
        return _verdict(UNKNOWN, "needs more runs", confirm=unsure, drop=drop)
    return _verdict(UNPROTECTED, "no case clearly falls", drop=drop)


def _verdict(
    status: str,
    reason: str,
    cases: list[str] | None = None,
    *,
    confirm: list[str] | None = None,
    drop: float | None = None,
) -> Verdict:
    return {
        "status": status,
        "reason": reason,
        "protective_cases": sorted(cases or []),
        "confirm_cases": sorted(confirm or []),
        "drop": drop,
    }
