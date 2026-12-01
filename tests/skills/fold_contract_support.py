"""Shared helpers for the skill fold contract tests."""

from __future__ import annotations

from pathlib import Path


def require(condition: object, message: str = "") -> None:
    """Raise AssertionError with a message when the condition is falsy."""
    if not condition:
        raise AssertionError(message)


def read_text(path: Path) -> str:
    """Return the UTF-8 text of a file."""
    return path.read_text(encoding="utf-8")


def frontmatter_description(template: str) -> str:
    """Return the quoted description from a skill template frontmatter."""
    prefix = 'description: "'
    line = next(item for item in template.splitlines() if item.startswith(prefix))
    return line[len(prefix) : -1].replace('\\"', '"')
