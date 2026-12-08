"""Copy-step helpers for `scripts/build_lean_plugin.py`.

The build script stages a copy of the plugin and rewrites it. These helpers
read files as UTF-8, set one skill to user-started, point reinstall hints to
the lean marketplace, and hash the finished tree.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

from scripts.lean_frontmatter import FrontmatterError, set_user_started

if TYPE_CHECKING:
    import re
    from collections.abc import Iterable
    from pathlib import Path


def tree_digest(root: Path) -> str:
    """SHA-256 over every file's relative path and bytes, in sorted path order.

    Skips `__pycache__` folders and `.pyc` files, as the copy does, so bytecode
    that a hook writes later does not change the digest.

    Args:
        root: The folder to hash.

    Returns:
        The hex digest.
    """
    h = hashlib.sha256()
    files = (
        p
        for p in root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    for path in sorted(files):
        name = path.relative_to(root).as_posix().encode("utf-8")
        h.update(name + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def read_utf8(path: Path, rel: str) -> str:
    """Return the file's text.

    Args:
        path: The file to read.
        rel: The path to show in an error message.

    Returns:
        The decoded text.

    Raises:
        FrontmatterError: The file is not UTF-8.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        reason = f"not UTF-8 ({exc.reason})"
        raise FrontmatterError(reason, rel) from None


def set_skill_user_started(skill_md: Path, rel: str) -> None:
    """Rewrite one SKILL.md in place.

    Args:
        skill_md: The SKILL.md to rewrite.
        rel: The path to show in an error message.

    Raises:
        FrontmatterError: The file is not UTF-8, or its frontmatter is
            missing, is not a YAML mapping, or cannot be set with a one-line
            rewrite.
    """
    raw = read_utf8(skill_md, rel)
    try:
        lean_text = set_user_started(raw)
    except FrontmatterError as exc:
        raise FrontmatterError(str(exc), rel) from None
    skill_md.write_bytes(lean_text.encode("utf-8"))


def rewrite_hints(
    staging: Path, hint_files: Iterable[str], pattern: re.Pattern[str], replacement: str
) -> int:
    """Point the reinstall hint in each hook file to the lean marketplace.

    Args:
        staging: The staged plugin folder.
        hint_files: The hook files, relative to `staging`, that can hold the hint.
        pattern: The text to replace.
        replacement: The lean marketplace hint.

    Returns:
        The number of hints rewritten.
    """
    hints = 0
    for rel in hint_files:
        path = staging / rel
        if path.is_file():
            text, count = pattern.subn(replacement, read_utf8(path, rel))
            path.write_bytes(text.encode("utf-8"))
            hints += count
    return hints
