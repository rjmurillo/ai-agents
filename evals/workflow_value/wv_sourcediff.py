"""Tell whether a run changed the source or tests of its sandbox work tree."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

from .forge import proc

if TYPE_CHECKING:
    from . import wv_fixture

GIT_TIMEOUT = 60


def _changed_paths(sandbox: wv_fixture.Sandbox) -> list[str] | None:
    """List the paths that differ from the head and the untracked source and test paths.

    Only the `.gitignore` files hide an untracked path. A run can list a new
    source file in `.git/info/exclude`, and a global excludes file can name it
    too, so neither of them may hide a path.

    Returns:
        The paths, or None when a git command exits non-zero.
    """
    commands = (
        ("diff", "--name-only", sandbox.head_sha),
        ("ls-files", "--others", "--exclude-per-directory=.gitignore", "src", "tests"),
    )
    paths: list[str] = []
    for args in commands:
        done = proc.run(["git", *args], sandbox.work, dict(os.environ), limit=GIT_TIMEOUT)
        if done.returncode != 0:
            return None
        paths += [line for line in done.stdout.splitlines() if line.strip()]
    return paths


BUILD_LEFTOVER = re.compile(r"(^|/)(__pycache__|\.pytest_cache)/|\.pyc$")


def source_changed(sandbox: wv_fixture.Sandbox, deliverable: str) -> bool:
    """True when the work tree's source or tests differ from the initial commit.

    Files that a test run leaves behind (`__pycache__`, `.pytest_cache`) do not count.
    A git command that exits non-zero counts as changed: the tree cannot be shown clean.

    Returns:
        Whether any such file changed.
    """
    changed = _changed_paths(sandbox)
    return changed is None or any(
        path != deliverable and not BUILD_LEFTOVER.search(path) for path in changed
    )
