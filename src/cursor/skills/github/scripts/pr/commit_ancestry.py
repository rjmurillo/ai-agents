"""Classify a commit SHA against a pull request head in a local clone.

Split out of check_review_thread_resolution_shas.py to keep that script under
the 500-line taste limit. Stdlib only, so it runs under bare python3. Whether the
commit's change still stands at the head is the job of fix_presence.py.
"""

from __future__ import annotations

import functools
import re
from typing import TYPE_CHECKING

from git_process import git_error, run_git

if TYPE_CHECKING:
    from git_process import Git

_HEX_SHA = re.compile(r"[0-9a-fA-F]{4,40}")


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

    ``git`` replaces ``run_git`` for a caller with its own limits. It already knows its
    clone, so ``repo_path`` is not used then.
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
