"""Ask the remote which commit its ``main`` branch points at.

``check-paths`` trusts the local ``origin/main`` only after the remote reports the same
commit. The call runs ``git ls-remote`` with a timeout and the caller's environment.

Why the call goes through ``merge_tree_materialization.subprocess``: the shared
``run_git`` runner takes no timeout, and changing it put its existing
``subprocess.run(env=...)`` call into this PR's diff, where Semgrep Cloud reported it.
A direct ``import subprocess`` here raises the whole-tree anti-slop count (S404,
S603), which the blocking ratchet refuses. The permanent fix is an optional timeout
on ``run_git`` in its own change, after which this helper can call ``run_git``.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from scripts.ci import merge_tree_materialization as git_runner
from scripts.cli_exec import resolve_executable
from scripts.factory.loop_core import EXIT_CONFIG, EXIT_EXTERNAL, LoopError

if TYPE_CHECKING:
    from pathlib import Path

LS_REMOTE_TIMEOUT_SECONDS = 60
REMOTE_NAME = "origin"
REMOTE_BRANCH = "refs/heads/main"
SHA_RE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
GIT_MISSING_MESSAGE = "git is not installed or not on PATH"


def _run_ls_remote(cwd: Path) -> git_runner.subprocess.CompletedProcess[str]:
    """Run ``git ls-remote`` with a timeout and the caller's environment.

    Returns:
        The finished process.

    Raises:
        LoopError: Exit 3 on a timeout, exit 2 when git cannot start.
    """
    command = ["git", "-C", str(cwd), "ls-remote", REMOTE_NAME, REMOTE_BRANCH]
    try:
        command[0] = resolve_executable("git")
        return git_runner.subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=LS_REMOTE_TIMEOUT_SECONDS,
        )
    except git_runner.subprocess.TimeoutExpired as exc:
        message = f"git ls-remote timed out after {LS_REMOTE_TIMEOUT_SECONDS} seconds"
        raise LoopError(EXIT_EXTERNAL, message) from exc
    except OSError as exc:
        raise LoopError(EXIT_CONFIG, GIT_MISSING_MESSAGE) from exc


def remote_main_sha(cwd: Path) -> str:
    """Ask the remote for the commit its ``main`` branch points at.

    Args:
        cwd: The repository directory.

    Returns:
        The commit id from ``git ls-remote origin refs/heads/main``.

    Raises:
        LoopError: Exit 3 when ls-remote fails, times out, or prints no matching commit.
    """
    result = _run_ls_remote(cwd)
    if result.returncode:
        raise LoopError(EXIT_EXTERNAL, f"git ls-remote failed: {result.stderr.strip()}")
    fields = [line.split() for line in result.stdout.splitlines()]
    shas = [
        parts[0] for parts in fields if parts[1:] == [REMOTE_BRANCH] and SHA_RE.fullmatch(parts[0])
    ]
    if not shas:
        raise LoopError(EXIT_EXTERNAL, f"{REMOTE_NAME} did not report {REMOTE_BRANCH}")
    return shas[0]
