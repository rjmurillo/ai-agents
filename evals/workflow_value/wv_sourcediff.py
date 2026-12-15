"""Tell whether a run changed the source or tests of its sandbox work tree."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

from .forge import proc

if TYPE_CHECKING:
    from pathlib import Path

    from . import wv_fixture

GIT_TIMEOUT = 60


def _git_lines(work: Path, *args: str) -> list[str]:
    done = proc.run(["git", *args], work, dict(os.environ), limit=GIT_TIMEOUT)
    return [line for line in done.stdout.splitlines() if line.strip()]


BUILD_LEFTOVER = re.compile(r"(^|/)(__pycache__|\.pytest_cache)/|\.pyc$")


def source_changed(sandbox: wv_fixture.Sandbox, deliverable: str) -> bool:
    """True when the work tree's source or tests differ from the initial commit.

    Files that a test run leaves behind (`__pycache__`, `.pytest_cache`) do not count.

    Returns:
        Whether any such file changed.
    """
    changed = _git_lines(sandbox.work, "diff", "--name-only", sandbox.head_sha)
    changed += _git_lines(
        sandbox.work, "ls-files", "--others", "--exclude-standard", "src", "tests"
    )
    return any(path != deliverable and not BUILD_LEFTOVER.search(path) for path in changed)
