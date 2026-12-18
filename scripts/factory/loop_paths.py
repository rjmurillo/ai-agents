"""The ``check-paths`` subcommand: fail when a diff touches a protected path.

The protected list comes from the blueprint at the base ref, never from the working
tree. A fix branch that edits the blueprint to drop a protected entry gains nothing.
"""

from __future__ import annotations

import argparse
import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

import yaml

from scripts.factory.loop_config import value_matches
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    REPO_ROOT,
    JsonObject,
    LoopError,
    blueprint_repo_path,
)

GIT_TIMEOUT_SECONDS = 30


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Translate a protected-path glob. ``**/`` spans directories, ``dir/**`` covers the tree."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out))


def match_protected(path: str, patterns: Sequence[str]) -> str | None:
    """Return the first pattern that covers ``path``, or None."""
    normalized = path[2:] if path.startswith("./") else path
    for pattern in patterns:
        if glob_to_regex(pattern).fullmatch(normalized):
            return pattern
    return None


def _check_ref(base: str) -> None:
    if not base or base.startswith("-"):
        raise LoopError(EXIT_LOGIC, f"invalid base ref {base!r}")


def run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_SECONDS,
            cwd=cwd,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LoopError(EXIT_EXTERNAL, f"git {args[0]} failed to run: {exc}") from exc


def _git_lines(args: list[str], cwd: Path) -> list[str]:
    result = run_git(args, cwd)
    if result.returncode != 0:
        raise LoopError(EXIT_EXTERNAL, f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return [line for line in result.stdout.split("\0") if line]


def changed_paths(base: str, cwd: Path) -> list[str]:
    """Committed (``base...HEAD``), uncommitted, and untracked paths, sorted and unique.

    ``--no-renames`` lists the old path of a rename, so moving a file out of a
    protected directory is still caught.
    """
    _check_ref(base)
    found: set[str] = set()
    found.update(_git_lines(["diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"], cwd))
    found.update(_git_lines(["diff", "--name-only", "--no-renames", "-z", "HEAD"], cwd))
    found.update(_git_lines(["ls-files", "--others", "--exclude-standard", "-z"], cwd))
    return sorted(found)


def load_protected_paths(base: str, blueprint: Path, repo_root: Path) -> list[str]:
    """``config.protected_paths`` from the blueprint as committed at ``base``.

    Raises exit 2 when the base ref has no blueprint or its list is unusable.
    """
    _check_ref(base)
    rel = blueprint_repo_path(blueprint)
    result = run_git(["show", f"{base}:{rel}"], repo_root)
    if result.returncode != 0:
        raise LoopError(
            EXIT_CONFIG,
            f"base ref {base} has no blueprint at {rel}: {result.stderr.strip()}",
        )
    try:
        data: object = yaml.safe_load(result.stdout)
    except yaml.YAMLError as exc:
        raise LoopError(EXIT_CONFIG, f"blueprint at {base}:{rel} is not valid YAML: {exc}") from exc
    config = data.get("config") if isinstance(data, dict) else None
    paths = config.get("protected_paths") if isinstance(config, dict) else None
    if not value_matches(paths, "list[str]", {}) or not paths:
        raise LoopError(EXIT_CONFIG, f"blueprint at {base}:{rel} has no protected_paths list")
    return list(paths)


def cmd_check_paths(args: argparse.Namespace) -> tuple[int, JsonObject]:
    patterns = load_protected_paths(args.base, args.blueprint, REPO_ROOT)
    paths = changed_paths(args.base, REPO_ROOT)
    offending = [
        {"path": path, "pattern": pattern}
        for path in paths
        if (pattern := match_protected(path, patterns))
    ]
    payload: JsonObject = {
        "base": args.base,
        "protected_from": f"{args.base}:{blueprint_repo_path(args.blueprint)}",
        "checked": len(paths),
        "offending": offending,
    }
    return (EXIT_LOGIC if offending else EXIT_OK), payload
