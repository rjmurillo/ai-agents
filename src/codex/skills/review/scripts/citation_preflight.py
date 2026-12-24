#!/usr/bin/env python3
"""Citation preflight for /review: find stale inbound citations before any axis runs.

A branch that moves lines in a file breaks each ``path:line`` citation that
points into that file, on lines the branch never touched. A repository can hold
a checker for this at ``scripts/validation/citation_reverse_pass.py``. When only
a pre-push hook runs that checker, the failure lands after the review marker,
and the fix makes the marker stale (issue #7880). This step runs the same
checker first.

The checker comes from the base branch, never from the branch under review. The
step reads ``scripts/`` at the base commit with ``git archive``, writes its Python
files to a private temporary tree, and runs that copy with ``-I``. A branch that
changes the checker is judged by the base version until it merges, so its own
version can still fail at push. The base branch must be one you trust to run.
The checker reads commits, so commit first: an uncommitted edit is not checked.

The last line of stdout is the result, ``Citation preflight: <STATE>``:

    CLEAN           the checker ran and found nothing new
    STALE           the checker ran and listed at least one stale citation
    NOT APPLICABLE  the base branch holds no checker
    NOT RUN         no result; the reason follows in parentheses

EXIT CODES (ADR-035):
    0  CLEAN or NOT APPLICABLE
    1  STALE
    2  NOT RUN, or a usage error

vendor-portability: declared. ``scripts/validation/citation_reverse_pass.py`` names
the reviewed repository's own file on its base branch.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import NoReturn

from codeql_scanner_guard import run_process

CHECKER = "scripts/validation/citation_reverse_pass.py"
# The checker imports its siblings and other scripts/ packages, so copy the tree.
CHECKER_TREE = "scripts"
# The checker exits 1 on findings, and so does a Python crash. Only this text,
# from the checker's own summary line, makes an exit 1 a finding.
FINDINGS_TEXT = "stale citation(s)"
GIT_TIMEOUT_SECONDS = 60
CHECKER_TIMEOUT_SECONDS = 600


def not_run(reason: str) -> NoReturn:
    """Stop: the preflight has no result.

    Raises:
        RuntimeError: always, with ``reason``.
    """
    raise RuntimeError(reason)


def tail(text: str) -> str:
    """Join the last lines of an error text, where tools put the cause.

    Returns:
        Up to three lines, or ``no output``.
    """
    return "; ".join(text.strip().splitlines()[-3:]) or "no output"


def child_env() -> dict[str, str]:
    """Copy the environment without the caller's ``GIT_*`` variables.

    An inherited ``GIT_DIR`` or ``GIT_WORK_TREE`` makes git read another repository,
    whose clean result would hide a stale citation in this one.

    Returns:
        The environment for git and for the checker.
    """
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}


def git(root: Path, *args: str) -> bytes:
    """Run git in ``root``, and stop the preflight when it fails.

    Returns:
        Its stdout.
    """
    done = run_process(["git", *args], root, GIT_TIMEOUT_SECONDS, child_env())
    if done.returncode != 0:
        not_run(f"git {args[0]} failed: {tail(done.stderr.decode('utf-8', errors='replace'))}")
    return done.stdout


def resolve_base(root: Path, base_branch: str) -> str:
    """Resolve the remote-tracking branch by its full name.

    A short name is not safe here, because this commit supplies the code that runs:
    git reads ``origin/main`` as a tag of that name before the remote branch.

    Returns:
        The commit SHA of ``refs/remotes/origin/<base>``.
    """
    ref = f"refs/remotes/origin/{base_branch.removeprefix('origin/')}"
    command = ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"]
    probe = run_process(command, root, GIT_TIMEOUT_SECONDS, child_env())
    if probe.returncode != 0:
        not_run(f"{ref} does not resolve; fetch it")
    return probe.stdout.decode("ascii").strip()


def copy_base_scripts(root: Path, base_sha: str, target: Path) -> None:
    """Write the base commit's ``scripts/**/*.py`` under ``target``.

    Only regular files are written. A link or a path that leaves ``target`` is refused.
    """
    archive = git(root, "archive", "--format=tar", base_sha, "--", CHECKER_TREE)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts
            if member.isdir() or not member.name.endswith(".py"):
                continue
            source = tar.extractfile(member) if member.isreg() else None
            if source is None or parts[0] != CHECKER_TREE or ".." in parts:
                not_run(f"unsafe path in the base scripts: {member.name}")
            path = target.joinpath(*parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(source.read())


def run_checker(root: Path, base_sha: str, tree: Path) -> int:
    """Run the copied checker against ``root`` and print its output.

    Returns:
        0 when clean and 1 with findings. Any other result stops the preflight.
    """
    argv = [sys.executable, "-I", "-X", "utf8", str(tree / CHECKER)]
    argv += ["--repo-root", str(root), "--base", base_sha]
    done = run_process(argv, root, CHECKER_TIMEOUT_SECONDS, child_env())
    output = done.stdout.decode("utf-8", errors="replace")
    if done.returncode and not (done.returncode == 1 and FINDINGS_TEXT in output):
        error = done.stderr.decode("utf-8", errors="replace") or output
        not_run(f"the checker exited {done.returncode}: {tail(error)}")
    print(output.rstrip())
    return done.returncode


def check(start: Path, base_branch: str) -> tuple[int, str]:
    """Run the base branch's checker, if it holds one.

    Returns:
        The exit code and the state.
    """
    top = git(start, "rev-parse", "--show-toplevel")
    root = Path(top.decode("utf-8", errors="surrogateescape").rstrip("\r\n"))
    base_sha = resolve_base(root, base_branch)
    if not git(root, "ls-tree", "--name-only", base_sha, "--", CHECKER):
        return 0, "NOT APPLICABLE (the base branch holds no checker)"
    with tempfile.TemporaryDirectory(prefix="citation-preflight-") as scratch:
        copy_base_scripts(root, base_sha, Path(scratch))
        code = run_checker(root, base_sha, Path(scratch))
    return code, "STALE" if code else "CLEAN"


def preflight(start: Path, base_branch: str) -> int:
    """Run the check and print the result line.

    An uncaught fault would exit 1, which reads as STALE, so each fault that git, the
    file system, the archive or the console can raise becomes NOT RUN. The reason is
    one line of ASCII, so this print cannot fault itself.

    Returns:
        The exit code the module docstring documents.
    """
    try:
        code, state = check(start, base_branch)
    except (RuntimeError, OSError, ValueError, tarfile.TarError) as exc:
        reason = tail(str(exc)).encode("ascii", "backslashreplace").decode("ascii")
        code, state = 2, f"NOT RUN ({reason})"
    print(f"Citation preflight: {state}")
    return code


def build_parser() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The argument parser.
    """
    parser = argparse.ArgumentParser(description="Find stale inbound citations before a review.")
    parser.add_argument(
        "--base-branch",
        required=True,
        help="Base branch on origin, as main or origin/main.",
    )
    parser.add_argument("--repo-root", type=Path, default=Path(), help="Default: current dir.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run the preflight.

    Returns:
        The process exit code.
    """
    args = build_parser().parse_args(argv)
    return preflight(args.repo_root, args.base_branch)


if __name__ == "__main__":
    raise SystemExit(main())
