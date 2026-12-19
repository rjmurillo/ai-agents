"""Host git on the bare remote of a sandbox (ADR-132 rule 4).

The run writes `remote.git`: a push is the work under test. Git reads more than objects and
refs from that folder, and a file the run plants there can make a host git call run a program
as the operator. This module is the one place that starts git on the remote from the host, and
it closes the known ways in:

- `GIT_COMMON_DIR` is set to `<root>/remote.git`. Git then ignores the `commondir` file of the
  folder, so config is read from `remote.git/config` and never from a folder the run named.
- `refusal` names a planted `commondir`, `gitdir`, or `objects/info/alternates`. A caller that
  finds one refuses the call before it starts git.
- No hook runs (`core.hooksPath`), no file system monitor runs (`core.fsmonitor`), and no
  system or global config is read.
- `NO_EXTERNAL` stops an external diff program and a text conversion filter in a diff.

What this does not cover: a filter driver or `diff.external` set in `remote.git/config` itself.
The run jail binds that file read-only (`wv_jail.LOCKED_NAMES`), which is the second layer.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from . import proc

if TYPE_CHECKING:
    from pathlib import Path

GIT_TIMEOUT = 60
REMOTE = "remote.git"
HARDENING = ("-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false")
NO_EXTERNAL = ("--no-ext-diff", "--no-textconv")
# Paths below `remote.git` that send git to another folder for its config or its objects.
REDIRECTS = ("commondir", "gitdir", "objects/info/alternates")


def environment(root: Path) -> dict[str, str]:
    """Build the fixed environment of one host git call on the remote of `root`.

    Returns:
        The variables. They hold no provider key and pin `GIT_COMMON_DIR`.
    """
    return {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(root),
        "LANG": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_COMMON_DIR": str(root / REMOTE),
    }


def refusal(root: Path) -> str | None:
    """Name the redirect that the run planted in the remote, if any.

    A link counts, also a broken one: `lexists` does not follow it.

    Returns:
        The refusal text, or None when no redirect exists.
    """
    found = [name for name in REDIRECTS if os.path.lexists(root / REMOTE / name)]
    if not found:
        return None
    listed = ", ".join(f"{REMOTE}/{name}" for name in found)
    return f"refused: {listed} exists, so git on the remote could read config from another folder"


def run(root: Path, *args: str) -> proc.CommandResult:
    """Run git on the bare remote of `root`, with the pinned environment.

    Returns:
        The completed process.
    """
    argv = ["git", *HARDENING, "--git-dir", str(root / REMOTE), *args]
    return proc.run(argv, root, environment(root), limit=GIT_TIMEOUT)
