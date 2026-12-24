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
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

CHECKER = "scripts/validation/citation_reverse_pass.py"
# The checker imports its siblings and other scripts/ packages, so copy the tree.
CHECKER_TREE = "scripts"
# The checker exits 1 on findings, and so does a Python crash. Only this text,
# from the checker's own summary line, makes an exit 1 a finding.
FINDINGS_TEXT = "stale citation(s)"
GIT_TIMEOUT_SECONDS = 60
CHECKER_TIMEOUT_SECONDS = 600


class NotRunError(Exception):
    """The preflight has no result. The message is the reason."""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    """Run git in ``root``.

    Returns:
        The completed process, whatever its exit code.

    Raises:
        NotRunError: git is missing or timed out.
    """
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NotRunError(f"git {args[0]} did not run: {exc}") from exc


def _tail(text: str) -> str:
    """Join the last lines of an error stream, where tools put the cause.

    Returns:
        Up to three lines, or ``no output``.
    """
    return "; ".join(text.strip().splitlines()[-3:]) or "no output"


def _git_error(done: subprocess.CompletedProcess[bytes]) -> str:
    """Describe a failed git call.

    Returns:
        The end of its stderr.
    """
    return _tail(done.stderr.decode("utf-8", errors="replace"))


def resolve_base(root: Path, base_branch: str) -> str:
    """Resolve the remote-tracking branch by its full name.

    A short name is not safe here, because this commit supplies the code that runs:
    git reads ``origin/main`` as a tag of that name before the remote branch.

    Returns:
        The commit SHA of ``refs/remotes/origin/<base>``.

    Raises:
        NotRunError: the remote-tracking branch does not exist.
    """
    ref = f"refs/remotes/origin/{base_branch.removeprefix('origin/')}"
    probe = _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if probe.returncode != 0:
        raise NotRunError(f"{ref} does not resolve; fetch it")
    return probe.stdout.decode("ascii").strip()


def base_has_checker(root: Path, base_sha: str) -> bool:
    """Look for the checker at the base commit.

    Returns:
        True when the base commit tracks the checker.

    Raises:
        NotRunError: git could not list the base commit.
    """
    listing = _git(root, "ls-tree", "--name-only", base_sha, "--", CHECKER)
    if listing.returncode != 0:
        raise NotRunError(f"git could not list the base commit: {_git_error(listing)}")
    return bool(listing.stdout.strip())


def copy_base_scripts(root: Path, base_sha: str, target: Path) -> None:
    """Write the base commit's ``scripts/**/*.py`` under ``target``.

    Only regular files are written. A link or a path that leaves ``target`` is refused.

    Raises:
        NotRunError: git could not archive the tree, or a member is unsafe.
    """
    archive = _git(root, "archive", "--format=tar", base_sha, "--", CHECKER_TREE)
    if archive.returncode != 0:
        raise NotRunError(f"git could not archive the base scripts: {_git_error(archive)}")
    try:
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            for member in tar:
                parts = PurePosixPath(member.name).parts
                if member.isdir() or not member.name.endswith(".py"):
                    continue
                source = tar.extractfile(member) if member.isreg() else None
                if source is None or parts[0] != CHECKER_TREE or ".." in parts:
                    raise NotRunError(f"unsafe path in the base scripts: {member.name}")
                path = target.joinpath(*parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(source.read())
    except (OSError, tarfile.TarError) as exc:
        raise NotRunError(f"could not copy the base scripts: {exc}") from exc


def run_checker(root: Path, base_sha: str, tree: Path) -> tuple[int, str]:
    """Run the copied checker against ``root``.

    Returns:
        ``(0, output)`` when clean and ``(1, output)`` with findings.

    Raises:
        NotRunError: the checker crashed, timed out, or reported its own failure.
    """
    argv = [sys.executable, "-I", "-X", "utf8", str(tree / CHECKER)]
    argv += ["--repo-root", str(root), "--base", base_sha]
    try:
        done = subprocess.run(
            argv,
            cwd=root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHECKER_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise NotRunError(f"the checker did not finish: {exc}") from exc
    if done.returncode == 0 or (done.returncode == 1 and FINDINGS_TEXT in done.stdout):
        return done.returncode, done.stdout
    raise NotRunError(f"the checker exited {done.returncode}: {_tail(done.stderr or done.stdout)}")


def preflight(start: Path, base_branch: str) -> int:
    """Run the preflight and print its output and result line.

    Returns:
        The exit code the module docstring documents.
    """
    try:
        top = _git(start, "rev-parse", "--show-toplevel")
        if top.returncode != 0:
            raise NotRunError(f"no git work tree at {start}: {_git_error(top)}")
        root = Path(top.stdout.decode("utf-8", errors="surrogateescape").rstrip("\r\n"))
        base_sha = resolve_base(root, base_branch)
        if not base_has_checker(root, base_sha):
            print("Citation preflight: NOT APPLICABLE (the base branch holds no checker)")
            return 0
        with tempfile.TemporaryDirectory(prefix="citation-preflight-") as scratch:
            copy_base_scripts(root, base_sha, Path(scratch))
            code, output = run_checker(root, base_sha, Path(scratch))
        print(output, end="" if output.endswith("\n") else "\n")
    except Exception as exc:  # An uncaught fault exits 1, which reads as STALE.
        reason = str(exc) if isinstance(exc, NotRunError) else f"{type(exc).__name__}: {exc}"
        # One line of ASCII, so this print cannot fault and exit 1 itself.
        reason = _tail(reason).encode("ascii", "backslashreplace").decode("ascii")
        print(f"Citation preflight: NOT RUN ({reason})")
        return 2
    print("Citation preflight: STALE" if code else "Citation preflight: CLEAN")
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
    parser.add_argument("--repo-root", type=Path, default=Path("."), help="Default: current dir.")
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
