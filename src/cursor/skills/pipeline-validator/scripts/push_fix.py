#!/usr/bin/env python3
"""Commit the named fix files and push the current branch.

The pipeline-validator driver calls this after the model edits files to fix a
failed run (ADR-127). It stages only the paths it is given, commits with a
``fix:`` message, and pushes the branch to ``origin`` as a fast-forward.

It never force-pushes, never skips hooks, and never pushes ``main`` or
``master`` or the default branch of ``origin``. When the push fails after the
commit, the same call again pushes the commit that is already there. It pushes
no other commit.

Exit codes (ADR-035): 0 ``NEXT: rerun-pipeline``; 1 a logic STOP (protected or
detached branch, path outside the repository, nothing to commit, unrelated
staged files, commits this script did not make, commit failure); 2 a config STOP; 3 a push the remote refused,
or a remote that gave no answer;
4 an auth failure.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _pv_ado import (
    COMMON_REASONS,
    Parser,
    StopError,
    Target,
    error_line,
    is_auth_failure,
    script_main,
    stop_for,
)
from _pv_protocol import SCRATCH_PARTS, Result, write_detail

SCRIPT = "push_fix.py"
REASONS = COMMON_REASONS | {
    "protected-branch",
    "bad-path",
    "nothing-to-commit",
    "unrelated-staged",
    "head-not-pushed",
    "commit-failed",
    "push-rejected",
}
# Hooks may build and test, so a commit or a push may use the whole call budget.
HOOK_TIMEOUT_SECONDS = 500
_MESSAGE_RE = re.compile(r"fix(\([a-z0-9._-]{1,40}\))?: [^\x00-\x1f\x7f]{1,200}")
_SYMREF_RE = re.compile(r"^ref: refs/heads/(\S+)\tHEAD$", re.MULTILINE)
_TRAILER_RE = re.compile(r"Co-Authored-By: [^\x00-\x1f\x7f<>]{1,100} <[^\s<>]{1,100}>")


def commit_message(value: str) -> str:
    if not _MESSAGE_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(
            "message must be one line: 'fix: <what>' or 'fix(scope): <what>'"
        )
    return value.strip()  # as git stores it, so a retry finds its own commit


def trailer(value: str) -> str:
    if not _TRAILER_RE.fullmatch(value):
        raise argparse.ArgumentTypeError("trailer must be 'Co-Authored-By: <name> <<email>>'")
    return value


def build_parser() -> Parser:
    parser = Parser(SCRIPT)
    parser.add_argument("--message", type=commit_message, required=True)
    parser.add_argument("--trailer", type=trailer)
    parser.add_argument("--path", action="append", required=True, dest="paths")
    return parser


def confine(root: Path, raw: str) -> str:
    """Return ``raw`` as a repository-relative path, or raise StopError when it escapes.

    The parent is resolved and the last part is not, so a symlink that the
    repository tracks is staged as the link itself.
    """
    if not raw or raw.startswith("-") or "\0" in raw:
        raise StopError("bad-path", 1, "a path is empty or starts with '-'")
    real_root = root.resolve()
    full = Path(os.path.normpath(real_root / raw))
    full = full.parent.resolve() / full.name
    if real_root not in full.parents or full.is_dir():
        raise StopError("bad-path", 1, f"{raw} is not a file in this repository")
    relative = full.relative_to(real_root)
    if ".git" in (part.lower() for part in relative.parts):
        raise StopError("bad-path", 1, f"{raw} is inside .git")
    if relative.parts[: len(SCRATCH_PARTS)] == SCRATCH_PARTS:
        raise StopError("bad-path", 1, f"{raw} is a log file of this skill")
    return relative.as_posix()


def _staged(target: Target) -> set[str]:
    listed = target.git("diff", "--cached", "--name-only", "--no-renames", "-z")
    if listed.code != 0:
        raise StopError("commit-failed", 1, error_line(listed))
    return {path for path in listed.stdout.split("\0") if path}


def _stage(target: Target, raw_paths: list[str]) -> tuple[int, list[str]]:
    """Stage only the named paths. Return how many are staged, and which this call added."""
    paths = [confine(target.root, raw) for raw in raw_paths]
    before = _staged(target)
    unrelated = sorted(before - set(paths))
    if unrelated:
        raise StopError(
            "unrelated-staged", 1, f"{len(unrelated)} other staged file(s), first {unrelated[0]}"
        )
    # A deleted folder is no folder on disk, but git would stage every file under it.
    tracked = target.git("--literal-pathspecs", "ls-files", "-z", "--", *paths)
    if set(filter(None, tracked.stdout.split("\0"))) - set(paths):
        raise StopError("bad-path", 1, "a path names a folder, not a file")
    # Literal: a path such as ":(top)*" must not act as a pathspec.
    added = target.git("--literal-pathspecs", "add", "--all", "--", *paths)
    if added.code != 0:
        raise StopError("bad-path", 1, error_line(added))
    staged = _staged(target)
    return len(staged), sorted(staged - before)


def _default_branch(target: Target) -> str:
    """Return the default branch of ``origin``, or an empty string when nobody names it."""
    local = target.git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD").stdout.strip()
    if local:
        return local.removeprefix("refs/remotes/origin/")
    asked = target.git("ls-remote", "--symref", "origin", "HEAD")
    if asked.code != 0:
        raise stop_for(asked)
    match = _SYMREF_RE.search(asked.stdout)
    return match.group(1) if match else ""


def _check_branch(target: Target, branch: str) -> None:
    """Raise StopError for a protected branch, or when that cannot be ruled out."""
    if branch in {"main", "master"}:
        raise StopError("protected-branch", 1, f"refusing to push {branch}")
    default = _default_branch(target)
    if default == branch:
        raise StopError("protected-branch", 1, f"refusing to push {branch}, the default branch")
    if not default:
        raise StopError("protected-branch", 1, "the default branch of origin is unknown")


def _check_unpushed(args: argparse.Namespace, target: Target, branch: str) -> None:
    """Raise StopError when a push would also send commits that this call did not make."""
    ahead = target.git("log", "--format=%s", f"refs/remotes/origin/{branch}..HEAD")
    if ahead.code != 0:
        raise StopError("head-not-pushed", 1, error_line(ahead))
    others = [subject for subject in ahead.stdout.splitlines() if subject != args.message]
    if others:
        raise StopError("head-not-pushed", 1, f"origin/{branch} lacks the commit: {others[0]}")


def _commit(args: argparse.Namespace, target: Target, result: Result, added: list[str]) -> None:
    trailers = [f"--trailer={args.trailer}"] if args.trailer else []
    done = target.git(
        "commit",
        "--quiet",
        f"--message={args.message}",
        *trailers,
        timeout=HOOK_TIMEOUT_SECONDS,
    )
    if done.code != 0:
        if added:
            # Left staged, they would read as the user's files on the next call.
            target.git("--literal-pathspecs", "reset", "--quiet", "--", *added)
        log = write_detail("commit-log", done.stdout + done.stderr, target.root)
        result.add("COMMIT_LOG", log)
        raise StopError("commit-failed", 1, error_line(done))


def _push(target: Target, branch: str, result: Result) -> None:
    ref = f"refs/heads/{branch}"
    pushed = target.git(
        "push", "--porcelain", "origin", f"{ref}:{ref}", timeout=HOOK_TIMEOUT_SECONDS
    )
    if pushed.code != 0:
        result.add("PUSH_LOG", write_detail("push-log", pushed.stdout + pushed.stderr, target.root))
        # Git prints this line after a hook or the server refused the refs, never after a
        # failed sign-in. A hook may print "403" or "permission denied" for its own reasons.
        refused = "failed to push some refs" in pushed.stderr
        if is_auth_failure(pushed) and not refused:
            raise StopError("auth-failed", 4, error_line(pushed))
        raise StopError("push-rejected", 3, error_line(pushed))


def push_fix(args: argparse.Namespace, target: Target, result: Result) -> Result:
    branch = target.branch()
    result.add("BRANCH", branch)
    _check_branch(target, branch)
    _check_unpushed(args, target, branch)
    staged, added = _stage(target, args.paths)
    if staged:
        _commit(args, target, result, added)
    head = target.head()
    remote = target.git("rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{branch}")
    if not staged and remote.stdout.strip() == head:
        raise StopError("nothing-to-commit", 1, "the named files hold no change")
    result.add("COMMITTED_FILES", staged)
    result.add("COMMIT", head)
    _push(target, branch, result)
    return result.next("rerun-pipeline")


def main(argv: list[str] | None = None) -> int:
    return script_main(sys.argv[1:] if argv is None else argv, build_parser(), REASONS, push_fix)


if __name__ == "__main__":
    sys.exit(main())
