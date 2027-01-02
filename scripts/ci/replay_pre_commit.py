#!/usr/bin/env python3
"""Run the real pre-commit hook in CI over every file a change touches.

A contributor can skip local hooks, so CI runs the same jobs again. The job list
stays in ``lefthook.yml`` alone: this program stages the change on its merge base
and runs ``lefthook run pre-commit``, so a job added to the hook is a job CI runs.

Steps:

1. Detach HEAD, then ``git reset --soft <merge base>``. The index and the working
   tree keep the change, so the hook sees each changed file as staged.
2. Run the hook with autofix on and ``--no-stage-fixed``.
3. Fail when the hook fails, or when the hook changed the index, a tracked file,
   or left a new file. A fixer that had work to do means the change was not fixed
   before it was pushed.
4. Put HEAD back where it was.

A hook job can skip when its tool is absent. ``--require-tool`` names each tool that
must be on PATH, so a runner without it fails and does not skip the job.

The change must be committed: the program refuses a tree with uncommitted work, so
a local run cannot mix that work into the replay.

EXIT CODES (ADR-035):
  0  - Success: the hook passed and changed nothing, or the change is empty
  1  - Error: a hook job failed, or a fixer changed a file
  2  - Error: usage/configuration (bad base, uncommitted work)
  3  - Error: a required tool is absent, or git or the hook runner did not start
       or timed out
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.validation.portability_git import (
    GIT_TIMEOUT_RETURN_CODE,
    run_git,
)

if TYPE_CHECKING:
    from collections.abc import Generator

EXIT_SUCCESS = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_EXTERNAL = 3

HOOK_TIMEOUT_SECONDS = 360
RUNNER = "scripts/validation/lefthook_runner.py"
REPRODUCE = (
    "Reproduce: uv run python scripts/ci/replay_pre_commit.py --base origin/main "
    "--require-tool actionlint --require-tool shellcheck --require-tool gitleaks. "
    "A rerun line above works only while the files are staged."
)
HOOK_ARGUMENTS = (
    "run",
    "pre-commit",
    "--no-auto-install",
    "--no-tty",
    "--no-stage-fixed",
    "--colors",
    "off",
)


def _git(root: Path, *arguments: str) -> str:
    """Run one git command.

    Returns:
        Its standard output.

    Raises:
        OSError: Git did not start.
        TimeoutError: Git passed its deadline.
        ValueError: Git refused the command.
    """
    result = run_git(root, *arguments)
    command = f"git {' '.join(arguments)}"
    if result is None:
        message = f"{command}: git did not start"
        raise OSError(message)
    if result.returncode != 0:
        message = f"{command}: {result.stderr.decode(errors='replace').strip()}"
        if result.returncode == GIT_TIMEOUT_RETURN_CODE:
            raise TimeoutError(message)
        raise ValueError(message)
    return result.stdout.decode("utf-8", errors="replace")


def _status(root: Path) -> list[str]:
    """Read the working tree status, untracked files included.

    Returns:
        One porcelain entry for each changed path.
    """
    output = _git(root, "status", "--porcelain=v1", "-z", "--no-renames", "-uall")
    return [entry for entry in output.split("\0") if entry]


def unfixed_paths(root: Path, head: str) -> list[str]:
    """Compare the index, the working tree, and the untracked files with ``head``.

    Returns:
        Each path that differs, sorted.
    """
    in_index = _git(root, "diff", "--cached", "--no-renames", "--name-only", "-z", head)
    in_tree = _git(root, "diff", "--no-renames", "--name-only", "-z", head)
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    names = {name for output in (in_index, in_tree, untracked) for name in output.split("\0")}
    return sorted(names - {""})


@contextmanager
def staged_on(root: Path, head: str, merge_base: str) -> Generator[None]:
    """Stage the change ``merge_base..head`` on a detached HEAD, then restore HEAD."""
    branch = _git(root, "rev-parse", "--symbolic-full-name", "HEAD").strip()
    _git(root, "checkout", "--quiet", "--detach", head)
    try:
        _git(root, "reset", "--quiet", "--soft", merge_base)
        yield
    finally:
        _git(root, "reset", "--quiet", "--soft", head)
        if branch.startswith("refs/heads/"):
            _git(root, "symbolic-ref", "HEAD", branch)


def _run_hook(root: Path) -> int:
    """Run the pre-commit hook with autofix on.

    Returns:
        The exit status of the hook.
    """
    environment = {**os.environ, "SKIP_AUTOFIX": "0"}
    sys.stdout.flush()
    return subprocess.run(
        [sys.executable, RUNNER, *HOOK_ARGUMENTS],
        cwd=root,
        env=environment,
        timeout=HOOK_TIMEOUT_SECONDS,
        check=False,
    ).returncode


def replay(root: Path, base: str) -> int:
    """Replay the hook over ``base...HEAD``.

    Returns:
        An ADR-035 exit code.

    Raises:
        ValueError: The checkout holds uncommitted work.
    """
    dirty = _status(root)
    if dirty:
        message = f"commit or remove this work first: {', '.join(dirty[:5])}"
        raise ValueError(message)
    head = _git(root, "rev-parse", "--verify", "HEAD^{commit}").strip()
    merge_base = _git(root, "merge-base", base, head).strip()
    if not _git(root, "diff", "--name-only", merge_base, head).strip():
        print(f"No file changed between {merge_base[:10]} and {head[:10]}. Nothing to replay.")
        return EXIT_SUCCESS

    with staged_on(root, head, merge_base):
        status = _run_hook(root)
        changed = unfixed_paths(root, head)
    if changed:
        print("::error::The pre-commit hook changed these files. Run the hook, then commit them:")
        for path in changed:
            print(f"  {path}")
    if status != 0:
        print(f"::error::The pre-commit hook failed with exit {status}.")
    if changed or status != 0:
        print(REPRODUCE)
        return EXIT_FAILED
    print(f"The pre-commit hook passed on the change {merge_base[:10]}..{head[:10]}.")
    return EXIT_SUCCESS


def main(argv: list[str] | None = None) -> int:
    """Parse the arguments and replay the hook.

    Returns:
        An ADR-035 exit code.
    """
    parser = argparse.ArgumentParser(description="Replay the pre-commit hook over a change.")
    parser.add_argument("--base", required=True, help="Revision the change is measured from.")
    parser.add_argument("--require-tool", action="append", default=[], metavar="NAME")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    absent = [tool for tool in args.require_tool if shutil.which(tool) is None]
    if absent:
        print(f"ERROR: not on PATH: {', '.join(absent)}", file=sys.stderr)
        return EXIT_EXTERNAL
    try:
        return replay(args.repo_root.resolve(), args.base)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_USAGE
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(main())
