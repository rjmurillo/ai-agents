"""Git repositories for the path normalization scanner tests."""

from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

LEAK = "leaked /home/runner/x\n"
IGNORED_REPORT = "cache/GENERATION-AUDIT.md"


def git(root: Path, *args: str, exit_code: int = 0) -> None:
    """Run git in ``root``.

    Raises:
        subprocess.CalledProcessError: Git did not end with ``exit_code``.
    """
    done = subprocess.run(["git", "-C", str(root), *args], check=False, capture_output=True)
    if done.returncode != exit_code:
        raise subprocess.CalledProcessError(done.returncode, done.args, done.stdout, done.stderr)


def init_leaking_repo(root: Path) -> None:
    """Make ``root`` a repository whose ignored ``cache/`` holds a leaking report.

    The ignore rule is not in a ``.gitignore``, so git lists no file at all.
    """
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "t")
    (root / ".git" / "info").mkdir(exist_ok=True)
    (root / ".git" / "info" / "exclude").write_text("cache/\n", encoding="utf-8")
    (root / "cache").mkdir()
    (root / IGNORED_REPORT).write_text(LEAK, encoding="utf-8")
