"""Shared helpers for the skill fold contract tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path


def require(condition, message=""):
    """Check a condition.

    Args:
        condition: The value that must be true.
        message: The failure text.

    Raises:
        AssertionError: The condition is false.
    """
    if not condition:
        raise AssertionError(message)


def read_text(path: Path) -> str:
    """Read a UTF-8 file.

    Args:
        path: The file to read.

    Returns:
        The file text.
    """
    return path.read_text(encoding="utf-8")


def frontmatter_description(template: str) -> str:
    """Read the quoted description from a skill template frontmatter.

    Args:
        template: The template text.

    Returns:
        The description without its quotes.
    """
    prefix = 'description: "'
    line = next(item for item in template.splitlines() if item.startswith(prefix))
    return line[len(prefix) : -1].replace('\\"', '"')
