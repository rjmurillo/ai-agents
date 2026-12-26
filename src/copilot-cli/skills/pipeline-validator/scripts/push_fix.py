"""Commit the named fix files and push the current branch.

The pipeline-validator driver calls this after the model edits files to fix a
failed run (ADR-127). It stages only the paths it is given, commits with a
``fix:`` message, and pushes the branch to ``origin`` as a fast-forward.

It never force-pushes, never skips hooks, and never pushes ``main`` or
``master`` or the default branch of ``origin``. When the push fails after the
commit, the same call again pushes the commit that is already there. It finds
that commit by its message, and refuses to push one with another message.

Exit codes (ADR-035): 0 ``NEXT: rerun-pipeline``; 1 a logic STOP (protected or
detached branch, path outside the repository, nothing to commit, unrelated
staged files, commits this script did not make, commit failure); 2 a config
STOP; 3 a push the remote refused, or a remote that gave no answer; 4 an auth
failure.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

# The locator runs this under python3 -I, which leaves the script folder out of sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pv_ado import (
    COMMON_REASONS,
    Parser,
    StopError,
    Target,
    error_line,
    failure,
    is_auth_failure,
    script_main,
)
from pv_exec import Budget
from pv_protocol import SCRATCH_PARTS, Result, write_detail

if TYPE_CHECKING:
    from pv_exec import Outcome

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
# Time kept back from a slow commit hook, so that the files can still be unstaged.
CLEANUP_SECONDS = 10
MESSAGE_RE = re.compile(r"fix(\([a-z0-9._-]{1,40}\))?: [^\x00-\x1f\x7f]{1,200}")
SYMREF_RE = re.compile(r"^ref: refs/heads/(\S+)\tHEAD$", re.MULTILINE)
TRAILER_RE = re.compile(r"Co-Authored-By: [^\x00-\x1f\x7f<>]{1,100} <[^\s<>]{1,100}>")


def commit_message(value: str) -> str:
    """Check a commit message for argparse.

    Returns:
        The message as git stores it, so a retry finds its own commit.

    Raises:
        argparse.ArgumentTypeError: ``value`` is not one ``fix:`` line.
    """
    if not MESSAGE_RE.fullmatch(value):
        message = "message must be one line: 'fix: <what>' or 'fix(scope): <what>'"
        raise argparse.ArgumentTypeError(message)
    return value.strip()


def trailer(value: str) -> str:
    """Check a commit trailer for argparse.

    Returns:
        ``value``.

    Raises:
        argparse.ArgumentTypeError: ``value`` is no co-author line.
    """
    if not TRAILER_RE.fullmatch(value):
        message = "trailer must be 'Co-Authored-By: <name> <<email>>'"
        raise argparse.ArgumentTypeError(message)
    return value


def build_parser() -> Parser:
    """Declare the arguments.

    Returns:
        The parser.
    """
    parser = Parser(SCRIPT)
    parser.add_argument("--message", type=commit_message, required=True)
    parser.add_argument("--trailer", type=trailer)
    parser.add_argument("--path", action="append", required=True, dest="paths")
    return parser


def path_problem(root: Path, full: Path) -> str:
    """Say why ``full`` may not be committed.

    Returns:
        The reason, or an empty string for a path that may.
    """
    if root not in full.parents or full.is_dir():
        return "is not a file in this repository"
    parts = full.relative_to(root).parts
    if ".git" in {part.lower() for part in parts}:
        return "is inside .git"
    return "is a log file of this skill" if parts[:2] == SCRATCH_PARTS else ""


def confine(root: Path, raw: str) -> str:
    """Resolve ``raw`` inside the repository.

    The parent is resolved and the last part is not, so a symlink that the
    repository tracks is staged as the link itself.

    Returns:
        The path relative to the repository.

    Raises:
        StopError: The path may not be committed.
    """
    if not raw or raw.startswith("-") or "\0" in raw:
        raise StopError(1, "bad-path", "a path is empty or starts with '-'")
    real_root = root.resolve()
    full = Path(os.path.normpath(real_root / raw))
    full = full.parent.resolve() / full.name
    problem = path_problem(real_root, full)
    if problem:
        raise StopError(1, "bad-path", f"{raw} {problem}")
    return full.relative_to(real_root).as_posix()


def file_set(listed: Outcome) -> set[str]:
    """Read a NUL-separated file list of git.

    Returns:
        The paths.

    Raises:
        StopError: Git failed.
    """
    if listed.code != 0:
        raise StopError(1, "commit-failed", error_line(listed))
    return {path for path in listed.stdout.split("\0") if path}


def staged_files(target: Target) -> set[str]:
    """List the staged files.

    Returns:
        Their paths.
    """
    return file_set(target.git("diff", "--cached", "--name-only", "--no-renames", "-z"))


def stage(target: Target, paths: list[str], branch: str) -> tuple[int, list[str]]:
    """Stage only the named paths.

    Returns:
        How many files are staged, and which this call added.

    Raises:
        StopError: Another file is staged, or a path is no file.
    """
    before = staged_files(target)
    unrelated = sorted(before - set(paths))
    if unrelated:
        detail = f"{len(unrelated)} other staged file(s), first {unrelated[0]}"
        raise StopError(1, "unrelated-staged", detail)
    # A deleted folder is no folder on disk, but git would stage every file under it.
    tracked = file_set(target.git("--literal-pathspecs", "ls-files", "-z", "--", *paths))
    if tracked - set(paths):
        raise StopError(1, "bad-path", "a path names a folder, not a file")
    # A deletion that is staged, or in the commit that waits, is gone from the index too.
    waiting = f"refs/remotes/origin/{branch}...HEAD"
    done = file_set(target.git("diff", "--name-only", "--no-renames", "-z", waiting))
    # A push that arrived leaves nothing waiting, so look at the last commit too.
    last = ("diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", "HEAD", "--")
    done |= before | file_set(target.git(*last))
    left = [
        path
        for path in paths
        if path in tracked or path not in done or os.path.lexists(target.root / path)
    ]
    if not left:
        return len(before), []
    # Literal: a path such as ":(top)*" must not act as a pathspec.
    added = target.git("--literal-pathspecs", "add", "--all", "--", *left)
    if added.code != 0:
        raise StopError(1, "bad-path", error_line(added))
    staged = staged_files(target)
    return len(staged), sorted(staged - before)


def default_branches(target: Target) -> set[str]:
    """Find the default branch of ``origin`` in the checkout and on the remote.

    The checkout keeps the name it cloned with, so the two can differ.

    Returns:
        Each name that one of them gives.

    Raises:
        StopError: The remote gave no answer.
    """
    local: str = target.git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD").stdout.strip()
    asked = target.git("ls-remote", "--symref", "origin", "HEAD")
    if asked.code != 0:
        raise StopError(*failure(asked))
    match = SYMREF_RE.search(asked.stdout)
    remote = match.group(1) if match else ""
    return {local.removeprefix("refs/remotes/origin/"), remote} - {""}


def check_branch(target: Target, branch: str) -> None:
    """Refuse a protected branch, and any branch when the default is unknown.

    Raises:
        StopError: ``branch`` may not be pushed.
    """
    defaults = {branch} if branch in {"main", "master"} else default_branches(target)
    if branch in defaults:
        raise StopError(1, "protected-branch", f"refusing to push {branch}")
    if not defaults:
        detail = "the default branch of origin is unknown"
        raise StopError(1, "protected-branch", detail)


def check_unpushed(message: str, target: Target, branch: str) -> None:
    """Refuse a push that would also send commits this script did not make.

    Raises:
        StopError: Such a commit exists.
    """
    target.fetch(branch)
    ahead = target.git("log", "--format=%s", f"refs/remotes/origin/{branch}..HEAD")
    others = [subject for subject in ahead.stdout.splitlines() if subject != message]
    if ahead.code != 0 or others:
        detail = f"origin/{branch} lacks the commit: {others[0]}" if others else error_line(ahead)
        raise StopError(1, "head-not-pushed", detail)


def commit(args: argparse.Namespace, target: Target, result: Result, added: list[str]) -> None:
    """Commit what is staged.

    Raises:
        StopError: Git or a hook refused the commit.
    """
    trailers = [f"--trailer={args.trailer}"] if args.trailer else []
    done = target.git(
        "commit",
        "--quiet",
        f"--message={args.message}",
        *trailers,
        timeout=min(HOOK_TIMEOUT_SECONDS, max(1, Budget.remaining() - CLEANUP_SECONDS)),
    )
    if done.code == 0:
        return
    if added:
        # Left staged, they would read as the user's files on the next call.
        target.git("--literal-pathspecs", "reset", "--quiet", "--", *added)
    result.add("COMMIT_LOG", write_detail("commit-log", done.stdout + done.stderr, target.root))
    raise StopError(1, "commit-failed", error_line(done))


def push(target: Target, branch: str, result: Result) -> None:
    """Push ``branch`` as a fast-forward.

    Raises:
        StopError: A hook, the remote, or the network refused the push.
    """
    ref = f"refs/heads/{branch}"
    pushed = target.git(
        "push", "--porcelain", "origin", f"{ref}:{ref}", timeout=HOOK_TIMEOUT_SECONDS
    )
    if pushed.code == 0:
        return
    result.add("PUSH_LOG", write_detail("push-log", pushed.stdout + pushed.stderr, target.root))
    # Git prints this line after a hook or the server refused the refs, never after a
    # failed sign-in. A hook may print "403" or "permission denied" for its own reasons.
    refused = "failed to push some refs" in pushed.stderr
    code, reason = (
        (4, "auth-failed") if is_auth_failure(pushed) and not refused else (3, "push-rejected")
    )
    raise StopError(code, reason, error_line(pushed))


def push_fix(args: argparse.Namespace, target: Target, result: Result) -> Result:
    """Commit the named files and push the branch.

    Returns:
        The ended result.

    Raises:
        StopError: The named files hold no change, and no earlier commit waits.
    """
    branch = target.branch()
    result.add("BRANCH", branch)
    check_branch(target, branch)
    check_unpushed(args.message, target, branch)
    staged, added = stage(target, [confine(target.root, raw) for raw in args.paths], branch)
    if staged:
        commit(args, target, result, added)
    head = target.head()
    arrived = target.origin_head(branch) == head
    # A push can arrive and still fail here, for example on a slow server hook.
    subject = target.git("log", "-1", "--format=%s").stdout.strip()
    if not staged and arrived and subject != args.message:
        raise StopError(1, "nothing-to-commit", "the named files hold no change")
    result.add("COMMITTED_FILES", staged)
    result.add("COMMIT", head)
    if not arrived:
        push(target, branch, result)
    return result.next("rerun-pipeline")


if __name__ == "__main__":
    sys.exit(script_main(build_parser(), REASONS, push_fix, sys.argv[1:]))
