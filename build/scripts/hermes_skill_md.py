"""Render one ``SKILL.md`` for a Hermes pack.

The Hermes pack build changes a ``SKILL.md`` in two ways before it writes it:

- it drops the frontmatter keys that Hermes does not read
  (``frontmatter_key_drop.drop_keys_from_skill_md``);
- it drops each body line that points at a file no pack carries, and each
  heading that such a drop leaves with nothing under it. A pointer to an
  absent file, or a heading with no text, would send a reader nowhere.

This module reads Markdown structure only: fenced frontmatter, ATX headings,
and fenced code blocks. It starts no process and reads no file.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from frontmatter_key_drop import drop_keys_from_skill_md, split_fenced_frontmatter

_HEADING = re.compile(r"^(#{1,6})\s")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def _fence_after(fence: tuple[str, int] | None, run: str, rest: str) -> tuple[str, int] | None:
    """Give the open fence after a fence line.

    A fence closes only on a line that has the same fence character, a run at
    least as long as the opening run, and no text after the run. A shorter
    run, or a run of the other character, is code.

    Returns:
        The ``(character, run length)`` of the fence that is open after the
        line, or ``None`` when the line closes the open fence.
    """
    if not fence:
        return (run[0], len(run))
    closes = run[0] == fence[0] and len(run) >= fence[1] and not rest.strip()
    return None if closes else fence


def _headings(lines: list[str]) -> list[tuple[int, int]]:
    """Find each ATX heading that is not inside a fenced code block.

    Returns:
        The ``(line index, level)`` of each heading, in document order.
    """
    found: list[tuple[int, int]] = []
    fence: tuple[str, int] | None = None
    for index, line in enumerate(lines):
        marker = _FENCE.match(line)
        if marker:
            fence = _fence_after(fence, marker.group(1), marker.group(2))
        elif not fence and (heading := _HEADING.match(line)):
            found.append((index, len(heading.group(1))))
    return found


def _emptied_sections(lines: list[str], dropped: set[int]) -> set[int]:
    """Find sections left empty by removing pointers, from children to parents.

    A section extends to the next heading of equal or shallower depth.
    Inspect its whole body, since removing a child heading can leave the
    child's instructions in place. Keep sections that were already empty.

    Returns:
        The additional line indexes to remove, including blank lines in
        sections that lost their last content.
    """
    gone = set(dropped)
    boundaries: list[tuple[int, int]] = []
    for start, level in reversed(_headings(lines)):
        while boundaries and boundaries[-1][1] > level:
            boundaries.pop()
        end = boundaries[-1][0] if boundaries else len(lines)
        boundaries.append((start, level))

        body = range(start + 1, end)
        if any(index in gone for index in body) and not any(
            lines[index].strip() for index in body if index not in gone
        ):
            gone.update(range(start, end))
    return gone - dropped


def drop_excluded_pointer_lines(text: str, skill: str, excluded_files: Iterable[str]) -> str:
    """Remove SKILL.md lines that point at a file no pack carries.

    An excluded file is absent from every pack, so a line naming it would
    send a Hermes user to nothing. A line counts when it names the excluded
    path relative to its skill, and the file is this skill's own or the line
    also names the owning skill in backticks. A heading whose section held
    only such lines goes with them. Frontmatter is never touched, because
    dropping a wrapped ``description`` line would corrupt it.

    Returns:
        The text without those lines, or the text itself when no line counts.
    """
    targets: list[tuple[str, str]] = []
    for entry in excluded_files:
        owner, _, rel = entry.partition("/")
        if rel:
            targets.append((owner, rel))
    parts = split_fenced_frontmatter(text)
    frontmatter, body = parts if parts is not None else ("", text)
    lines = body.splitlines(keepends=True)
    dropped = {
        index
        for index, line in enumerate(lines)
        if any(rel in line and (owner == skill or f"`{owner}`" in line) for owner, rel in targets)
    }
    if not dropped:
        return text
    gone = dropped | _emptied_sections(lines, dropped)
    return frontmatter + "".join(line for index, line in enumerate(lines) if index not in gone)


def render_skill_md(
    text: str, skill: str, frontmatter_drop: frozenset[str], excluded_files: Iterable[str]
) -> str:
    """Apply both Hermes changes to the ``SKILL.md`` text of ``skill``.

    Returns:
        The text without the dropped frontmatter keys and pointer lines.
    """
    kept = drop_keys_from_skill_md(text, frontmatter_drop)
    return drop_excluded_pointer_lines(kept, skill, excluded_files)
