"""Shared helpers for the skill fold contract tests."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DESCRIPTION_CAP = 200
# Every tree build_all.py renders a shipped skill into.
RENDERED_SKILL_ROOTS = (
    REPO_ROOT / ".claude" / "skills",
    REPO_ROOT / "src" / "claude" / "skills",
    REPO_ROOT / "src" / "codex" / "skills",
    REPO_ROOT / "src" / "copilot-cli" / "skills",
    REPO_ROOT / "src" / "cursor" / "skills",
    REPO_ROOT / "src" / "muse" / "skills",
    REPO_ROOT / "src" / "hermes" / "project-toolkit-knowledge" / "skills",
)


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
