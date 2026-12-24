"""The workspace of a skill harness run: fixture files, the skill, and the CLI process in it."""

from __future__ import annotations

import re
import shutil
from typing import TYPE_CHECKING

from _claude_cli import PROVIDER_LABEL
from _cli_transport import run_cli

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = ["fixture_installer", "require_version", "run_claude", "workspace_filler"]

_VERSION_RE = re.compile(r"^([0-9]+)\.([0-9]+)\.([0-9]+) \(Claude Code\)$")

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
        message = f"{PROVIDER_LABEL} harness fixture carries project settings"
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
            message = f"{PROVIDER_LABEL} harness link has no target in the workspace: {name}"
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
            message = f"{PROVIDER_LABEL} harness could not {step}: {type(exc).__name__}"
            raise RuntimeError(message) from None
        _refuse_outside_links(workspace)

    return _fill


def run_claude(
    argv: list[str],
    prompt: str | None,
    *,
    env: dict[str, str],
    timeout: float,
    fill: Callable[[Path], None] | None = None,
) -> str:
    """Run the CLI in a fresh workspace, filled first by `fill`, and return its stdout."""
    completed = run_cli(
        argv, prompt, provider_label=PROVIDER_LABEL, env=env, timeout=timeout, prepare=fill
    )
    return str(completed.stdout)


def require_version(executable: str, env: dict[str, str], minimum: tuple[int, int, int]) -> None:
    """Refuse a CLI older than `minimum`, which would ignore a safety setting.

    Raises:
        RuntimeError: the version is older, or the CLI did not report one.
    """
    output = run_claude([executable, "--version"], None, env=env, timeout=10)
    first_line, _, _ = output.strip().partition("\n")
    match = _VERSION_RE.fullmatch(first_line)
    if match is None or tuple(map(int, match.groups())) < minimum:
        needed = ".".join(map(str, minimum))
        message = f"The rule-activation harness requires Claude Code {needed} or later."
        raise RuntimeError(message)
