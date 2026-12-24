"""Classify a commit SHA against a pull request head in a local clone.

Split out of check_review_thread_resolution_shas.py to keep that script under
the 500-line taste limit. Stdlib only, so it runs under bare python3. Whether the
commit's change still stands at the head is the job of fix_presence.py.
"""

from __future__ import annotations

import functools
import os
import re
import subprocess
import tempfile
import time
from typing import IO, TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    # run_git for one repository: git arguments in, (returncode, stdout, stderr) out.
    Git = Callable[..., tuple[int, str, str]]

_GIT_TIMEOUT_SECONDS = 30
# A tree can name one subtree many times, so a small push can list a billion paths.
_MAX_OUTPUT_BYTES = 32 * 1024 * 1024
_POLL_SECONDS = 0.05
_HEX_SHA = re.compile(r"[0-9a-fA-F]{4,40}")


# Python encodes an argument for the locale, but git stores names as bytes, mostly UTF-8.
# Windows passes text to a process, so an argument stays as it is there.
def _encode(arg: str) -> str | bytes:
    if arg.isascii() or os.name == "nt":
        return arg
    return arg.encode("utf-8", errors="surrogateescape")


# Wait for the end. Returns why the process was stopped, or "" when it was not.
def _stop_at_limit(process: subprocess.Popen[bytes], output: IO[bytes], timeout: float) -> str:
    deadline = time.monotonic() + timeout
    reason = ""
    while not reason:
        try:
            process.wait(min(_POLL_SECONDS, timeout))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                reason = f"timed out after {timeout:.0f}s"
        if os.fstat(output.fileno()).st_size > _MAX_OUTPUT_BYTES:
            reason = f"printed more than {_MAX_OUTPUT_BYTES} bytes"
        if process.returncode is not None:
            return reason
    process.kill()
    process.wait()
    return reason


def run_git(
    repo_path: str,
    *args: str,
    timeout: float = _GIT_TIMEOUT_SECONDS,
    env: Mapping[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run git with a limit on its time and on the size of its output.

    Returns:
        (returncode, stdout, stderr). A git that cannot start, or that reached a
        limit, gives rc -1 and the reason as stderr. The output is not decoded in
        text mode, which turns a carriage return into a newline. ``surrogateescape``
        keeps a file name that is not UTF-8 exact, so it can go back to git.
    """
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        try:
            command = ["git", "-C", repo_path, *map(_encode, args)]
            process = subprocess.Popen(command, stdout=output, stderr=errors, env=env)
        except (OSError, ValueError) as exc:
            return -1, "", f"git could not run: {exc}"
        reason = _stop_at_limit(process, output, timeout)
        if reason:
            return -1, "", f"git {args[0]} {reason}"
        output.seek(0)
        errors.seek(0)
        stdout = output.read().decode("utf-8", errors="surrogateescape")
        return process.returncode, stdout, errors.read().decode("utf-8", errors="replace")


def git_error(stderr: str) -> str:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return f"git-error: {lines[0]}" if lines else "git-error"


def _classify_unresolved(sha: str, git: Git) -> tuple[bool, str, str]:
    returncode, stdout, stderr = git("rev-parse", f"--disambiguate={sha}")
    if returncode != 0:
        return False, "invalid", git_error(stderr)
    candidates = [line for line in stdout.splitlines() if line.strip()]
    if len(candidates) > 1:
        return False, "ambiguous", f"{len(candidates)} objects share this prefix"
    if candidates:
        return False, "invalid", "not-a-commit"
    return False, "invalid", "missing-object"


def _shadowing_ref(sha: str, git: Git) -> tuple[bool, str]:
    """Return (shadowed, git stderr): whether a ref is named like ``sha``.

    ``git rev-parse`` tries a ref of that name before an object-name prefix, so
    a branch or tag called ``abc1234`` makes a cited ``abc1234`` resolve to the
    ref's tip instead of the commit the reviewer meant. The names tried are the
    ``gitrevisions`` dwim list after ``$GIT_DIR/<name>``, which a lowercase
    ``sha`` cannot match (``check_ancestor`` lowercases).

    On a case-insensitive filesystem (macOS APFS and Windows NTFS defaults) a
    loose ref such as ``refs/heads/ABC1234`` also wins for ``abc1234``, yet
    ``for-each-ref`` lists it with its stored case. So every ref is listed once
    and compared casefolded against the exact names; ``for-each-ref`` also
    lists refs below a match, which the exact-name compare ignores. On a
    case-sensitive filesystem this flags ``refs/heads/ABC1234`` although git
    would not resolve it, which fails closed on a rare name.
    """
    exact = {
        name.casefold()
        for name in (
            f"refs/{sha}",
            f"refs/tags/{sha}",
            f"refs/heads/{sha}",
            f"refs/remotes/{sha}",
            f"refs/remotes/{sha}/HEAD",
        )
    }
    returncode, stdout, stderr = git("for-each-ref", "--format=%(refname)")
    if returncode != 0:
        return False, stderr or f"git for-each-ref exited {returncode}"
    return any(line.strip().casefold() in exact for line in stdout.splitlines()), ""


def check_ancestor(
    sha: str, head_sha: str, repo_path: str, git: Git | None = None
) -> tuple[bool, str, str]:
    """Classify a SHA as (reachable, status, detail).

    status is reachable, unreachable, ambiguous, or invalid; the gate fails on
    the last three. detail says why an invalid SHA failed: not-a-sha (not 4 to
    40 hex digits), ref-name-collision (a ref carries the same name; for an
    abbreviated SHA git would resolve the ref, not the commit, and a full
    40-digit SHA is refused the same way), missing-object (not in the local
    clone), not-a-commit, or git-error: <git's first stderr line>.

    The SHA is lowercased before git sees it. Object-name prefixes are case
    insensitive, but git reads an all-uppercase name as a root ref under
    ``$GIT_DIR`` (``$GIT_DIR/ABC1234``) before it tries an object. A lowercase
    name is never a root ref, so the first dwim entry cannot shadow it. The
    remaining ref dwim entries are checked by ``_shadowing_ref``, casefolded.

    ``git`` replaces ``run_git`` for a caller with its own limits.
    """
    if not _HEX_SHA.fullmatch(sha):
        return False, "invalid", "not-a-sha"
    sha = sha.lower()
    git = git or functools.partial(run_git, repo_path)
    # rev-parse --verify --quiet exits 1 when the name does not resolve to a
    # commit; any other nonzero exit is git itself failing.
    returncode, stdout, stderr = git("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}")
    if returncode == 1:
        return _classify_unresolved(sha, git)
    if returncode != 0:
        return False, "invalid", git_error(stderr)

    shadowed, probe_error = _shadowing_ref(sha, git)
    if probe_error:
        return False, "invalid", git_error(probe_error)
    if shadowed:
        return False, "invalid", "ref-name-collision"

    returncode, _, stderr = git("merge-base", "--is-ancestor", stdout.strip(), head_sha)
    if returncode == 0:
        return True, "reachable", ""
    if returncode == 1:
        return False, "unreachable", ""
    return False, "invalid", git_error(stderr)
