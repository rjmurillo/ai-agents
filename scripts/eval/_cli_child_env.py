"""What a CLI child gets: its environment variables and the files in its workspace.

`minimal_process_env` is the default-deny builder the Codex and Copilot cells
use. `inherited_process_env` is the inherit-by-default builder the Claude cell
uses. Both force the same few variables and apply overrides last.
`workspace_filler` fills the workspace of a skill harness run. `_cli_transport`
re-exports these three, so callers import them from there. `fixture_installer`
builds the fixture hook that a harness caller passes in.
"""

from __future__ import annotations

import os
import shutil
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = [
    "fixture_installer",
    "inherited_process_env",
    "minimal_process_env",
    "workspace_filler",
]


def minimal_process_env(
    *,
    allow: frozenset[str],
    blocked: frozenset[str],
    overrides: dict[str, str],
) -> dict[str, str]:
    """Build the child environment for one CLI run.

    `blocked` wins over `allow`. That ordering is the guard rail, not a
    detail: the API-billing credentials a subscription transport must not
    inherit are the same names its API-billed sibling puts in `allow`, and a
    future edit that adds one to both lists should fail closed.
    """
    env = {name: value for name in allow - blocked if (value := os.environ.get(name)) is not None}
    return _finish_child_env(env, overrides)


def _finish_child_env(env: dict[str, str], overrides: dict[str, str]) -> dict[str, str]:
    """Apply the variables every CLI child gets, then the transport's overrides."""
    env.setdefault("PATH", os.defpath)
    env["NO_COLOR"] = "1"
    env["PYTHONUTF8"] = "1"
    env.update(overrides)
    return env


def inherited_process_env(
    *,
    denied_names: frozenset[str],
    denied_prefixes: tuple[str, ...],
    overrides: dict[str, str],
) -> dict[str, str]:
    """Build a child environment that inherits the parent minus a deny list.

    The opposite default to `minimal_process_env`: everything the operator
    exported reaches the child unless it is named in `denied_names` or starts
    with one of `denied_prefixes`. Use it where the only names that matter are
    the few that would break the cell, and stripping the rest only breaks the
    operator's own setup (a proxy, a gateway, a CA bundle). `overrides` apply
    last, so a transport can put back a value it denied by prefix.
    """
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in denied_names and not name.startswith(denied_prefixes)
    }
    return _finish_child_env(env, overrides)


#: Project settings load in the child, so a fixture that carries one could grant
#: permissions or redirect the endpoint the credential is sent to.
_PROJECT_SETTINGS = (".claude/settings.json", ".claude/settings.local.json")


def fixture_installer(fixture_dir: Path) -> Callable[[Path], None]:
    """Build a `run_harness` prepare hook that copies a fixture directory.

    A link is copied as a link, so the run can refuse one that leaves the
    workspace. A followed link would hide that.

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
    """Run the hook, then refuse project settings and an unsafe link.

    Raises:
        RuntimeError: the hook left project settings in the workspace.
    """
    prepare(workspace)
    if any((workspace / name).exists() for name in _PROJECT_SETTINGS):
        message = "harness fixture carries project settings"
        raise RuntimeError(message)
    _refuse_outside_links(workspace)


def _refuse_outside_links(workspace: Path) -> None:
    """Refuse a link whose target is not in the workspace.

    A `.claude` link would send the skill copy outside. A file link would let an
    `@path` in a skill body read its target in a run without the read block. A
    broken link would score a skill or fixture that lacks one of its files.

    Raises:
        RuntimeError: a link leaves the workspace or has no target.
    """
    root = workspace.resolve()
    for path in workspace.rglob("*"):
        inside = path.exists() and path.resolve().is_relative_to(root)
        if path.is_symlink() and not inside:
            name = path.relative_to(workspace)
            message = f"harness link has no target in the workspace: {name}"
            raise RuntimeError(message)


def workspace_filler(
    prepare: Callable[[Path], None] | None,
    skill_dir: Path | None,
    skill_name: str | None,
    *,
    keep_links: bool,
) -> Callable[[Path], None]:
    """Build the hook that puts the fixture files, then a copy of the skill, in a workspace.

    `keep_links` copies a link in the skill as a link, so one that leaves the
    workspace stops the run. A run with tools needs it: a followed link would become
    a workspace file, which the read block allows.

    Returns:
        The hook. It raises RuntimeError on an unsafe fixture and on a filesystem
        failure (a dangling link, an unreadable file), so the runner records an
        errored cell.
    """

    def _fill(workspace: Path) -> None:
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
        _refuse_outside_links(workspace)

    return _fill
