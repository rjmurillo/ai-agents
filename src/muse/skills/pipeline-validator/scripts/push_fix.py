#!/usr/bin/env python3
"""Commit the named fix files and push the current branch.

The pipeline-validator driver calls this after the model edits files to fix a
failed run (ADR-127). It stages only the paths it is given, commits with a
``fix:`` message, and pushes the branch to ``origin`` as a fast-forward.

It never force-pushes, never skips hooks, and never pushes ``main`` or
``master`` or the branch the remote HEAD names. When the push fails after the
commit, the same call again pushes the commit that is already there.

Exit codes (ADR-035): 0 ``NEXT: rerun-pipeline``; 1 a logic STOP (protected or
detached branch, path outside the repository, nothing to commit, unrelated
staged files, commit failure); 2 a config STOP; 3 a push the remote refused;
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
)
from _pv_protocol import Result, write_detail

SCRIPT = "push_fix.py"
REASONS = (COMMON_REASONS - {"ado-error"}) | {
    "protected-branch",
    "bad-path",
    "nothing-to-commit",
    "unrelated-staged",
    "commit-failed",
    "push-rejected",
}
# Hooks may build and test, so a commit or a push may use the whole call budget.
HOOK_TIMEOUT_SECONDS = 500
_MESSAGE_RE = re.compile(r"fix(\([a-z0-9._-]{1,40}\))?: [^\x00-\x1f\x7f]{1,200}")
_TRAILER_RE = re.compile(r"Co-Authored-By: [^\x00-\x1f\x7f<>]{1,100} <[^\s<>]{1,100}>")


def commit_message(value: str) -> str:
    if not _MESSAGE_RE.fullmatch(value):
        raise argparse.ArgumentTypeError(
            "message must be one line: 'fix: <what>' or 'fix(scope): <what>'"
        )
    return value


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
    return relative.as_posix()


def _staged(target: Target) -> set[str]:
    listed = target.git("diff", "--cached", "--name-only", "--no-renames", "-z")
    if listed.code != 0:
        raise StopError("commit-failed", 1, error_line(listed))
    return {path for path in listed.stdout.split("\0") if path}


def _stage(target: Target, raw_paths: list[str]) -> int:
    """Stage only the named paths. Return how many are staged."""
    paths = [confine(target.root, raw) for raw in raw_paths]
    unrelated = sorted(_staged(target) - set(paths))
    if unrelated:
        raise StopError(
            "unrelated-staged", 1, f"{len(unrelated)} other staged file(s), first {unrelated[0]}"
        )
    # Literal: a path such as ":(top)*" must not act as a pathspec.
    added = target.git("--literal-pathspecs", "add", "--all", "--", *paths)
    if added.code != 0:
        raise StopError("bad-path", 1, error_line(added))
    return len(_staged(target))


def _is_protected(target: Target, branch: str) -> bool:
    default = target.git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD").stdout.strip()
    return branch in {"main", "master"} or default == f"refs/remotes/origin/{branch}"


def _commit(args: argparse.Namespace, target: Target, result: Result) -> None:
    trailers = [f"--trailer={args.trailer}"] if args.trailer else []
    done = target.git(
        "commit",
        "--quiet",
        f"--message={args.message}",
        *trailers,
        timeout=HOOK_TIMEOUT_SECONDS,
    )
    if done.code != 0:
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
        if is_auth_failure(pushed):
            raise StopError("auth-failed", 4, error_line(pushed))
        raise StopError("push-rejected", 3, error_line(pushed))


def push_fix(args: argparse.Namespace, target: Target, result: Result) -> Result:
    branch = target.branch()
    result.add("BRANCH", branch)
    if _is_protected(target, branch):
        raise StopError("protected-branch", 1, f"refusing to push {branch}")
    staged = _stage(target, args.paths)
    if staged:
        _commit(args, target, result)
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
