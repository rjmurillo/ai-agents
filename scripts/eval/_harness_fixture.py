"""Put a fixture directory in the workspace of a skill harness run (issue #7877)."""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = ["fixture_installer"]


def fixture_installer(fixture_dir: Path) -> Callable[[Path], None]:
    """Build a `run_harness` prepare hook that copies a fixture directory.

    A link is copied as a link. A followed link would turn a file from outside
    the fixture into a workspace file, which the CLI's read block allows.

    Returns:
        The hook. It copies the directory's contents, not the directory itself.

    Raises:
        ValueError: `fixture_dir` is not a directory.
    """
    source = fixture_dir.resolve()
    if not source.is_dir():
        message = f"fixture directory does not exist: {fixture_dir}"
        raise ValueError(message)

    def _install(workspace: Path) -> None:
        shutil.copytree(source, workspace, symlinks=True, dirs_exist_ok=True)

    return _install
