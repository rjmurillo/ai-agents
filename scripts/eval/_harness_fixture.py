"""Fill the workspace of a skill harness run: fixture files, then the skill (issue #7877)."""

from __future__ import annotations

import shutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = ["fixture_installer", "workspace_preparer"]

#: Project settings load in the child, so a fixture that carries one could grant
#: permissions or redirect the endpoint the credential is sent to.
_PROJECT_SETTINGS = (".claude/settings.json", ".claude/settings.local.json")


def fixture_installer(fixture_dir: Path) -> Callable[[Path], None]:
    """Build a `run_harness` prepare hook that copies a fixture directory.

    A link is copied as a link, so `workspace_preparer` can refuse one that
    leaves the workspace. A followed link would hide that.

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


def _install_fixture(prepare: Callable[[Path], None], workspace: Path) -> None:
    """Run the hook, then refuse project settings and a link that leaves the workspace.

    A `.claude` link would send the skill copy outside. A file link would let an
    `@path` in a skill body read its target in a run without the read block.

    Raises:
        RuntimeError: the hook left one of the two in the workspace.
    """
    prepare(workspace)
    if any((workspace / name).exists() for name in _PROJECT_SETTINGS):
        message = "harness fixture carries project settings"
        raise RuntimeError(message)
    root = workspace.resolve()
    for path in workspace.rglob("*"):
        if path.is_symlink() and not path.resolve().is_relative_to(root):
            message = f"harness fixture links outside the workspace: {path.relative_to(workspace)}"
            raise RuntimeError(message)


def workspace_preparer(
    prepare: Callable[[Path], None] | None,
    skill_dir: Path | None,
    skill_name: str | None,
    *,
    keep_links: bool,
) -> Callable[[Path], None]:
    """Build the `run_cli` prepare hook: fixture files first, then a copy of the skill.

    `keep_links` copies a link in the skill as a link. A run with tools needs it:
    a followed link would become a workspace file, which the read block allows.

    Returns:
        The hook. It raises a filesystem failure (a dangling link, an unreadable
        file) as RuntimeError, so the runner records the cell as errored.
    """

    def _prepare(workspace: Path) -> None:
        step = "prepare the workspace"
        try:
            if prepare is not None:
                _install_fixture(prepare, workspace)
            if skill_dir is not None:
                step = f"install skill {skill_name!r}"
                shutil.copytree(
                    skill_dir.resolve(),
                    workspace / ".claude" / "skills" / str(skill_name),
                    symlinks=keep_links,
                    ignore=shutil.ignore_patterns("__pycache__"),
                )
        except (OSError, shutil.Error) as exc:
            message = f"harness could not {step}: {type(exc).__name__}"
            raise RuntimeError(message) from None

    return _prepare
