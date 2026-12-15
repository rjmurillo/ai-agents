"""Tell whether a run changed the source or tests of its sandbox work tree."""

from __future__ import annotations

import os
import re
from typing import TYPE_CHECKING

from .forge import proc

if TYPE_CHECKING:
    from tests.bash_runner import CommandResult

    from . import wv_fixture

GIT_TIMEOUT = 60


def _git(sandbox: wv_fixture.Sandbox, args: tuple[str, ...]) -> CommandResult:
    """Run one git command in the work tree with the environment of the caller.

    Returns:
        The completed process.
    """
    return proc.run(["git", *args], sandbox.work, dict(os.environ), limit=GIT_TIMEOUT)


def _trim_trailing_spaces(line: str) -> str:
    """Drop the trailing spaces of one ignore rule, but keep a space that a backslash quotes.

    Returns:
        The rule without its unquoted trailing spaces.
    """
    keep, index = 0, 0
    while index < len(line):
        if line[index] == "\\":
            index += 1
            keep = min(index + 1, len(line))
        elif line[index] != " ":
            keep = index + 1
        index += 1
    return line[:keep]


def _base_ignore_rules(sandbox: wv_fixture.Sandbox) -> list[str] | None:
    """Read the rules of the root `.gitignore` of the head commit, never the work tree file.

    The run can write or edit a `.gitignore` in the work tree, so only the
    committed text may hide a path. A nested `.gitignore` of the head commit is
    not read: the six fixtures hold the root file only. Git cannot read rules
    from a pipe, so each rule goes to git as an `--exclude` flag. Blank lines
    and `#` lines are dropped here, as git drops them in a file.

    Returns:
        The rules, no rules when the commit has no such file, or None when a
        git command exits non-zero.
    """
    listed = _git(sandbox, ("ls-tree", "--name-only", sandbox.head_sha, "--", ".gitignore"))
    if listed.returncode != 0:
        return None
    if not listed.stdout.strip():
        return []
    shown = _git(sandbox, ("show", f"{sandbox.head_sha}:.gitignore"))
    if shown.returncode != 0:
        return None
    # Git ends a rule at a line feed only, and drops one carriage return before it.
    lines = shown.stdout.removeprefix("\ufeff").split("\n")
    trimmed = (_trim_trailing_spaces(line.removesuffix("\r")) for line in lines)
    return [rule for rule in trimmed if rule and not rule.startswith("#")]


def _changed_paths(sandbox: wv_fixture.Sandbox) -> list[str] | None:
    """List the paths that differ from the head and the untracked source and test paths.

    Only the root `.gitignore` of the head commit hides an untracked path. A
    `.gitignore` that the run writes or edits, in any folder, hides nothing. A
    run can list a new source file in `.git/info/exclude`, and a global
    excludes file can name it too, so neither of them may hide a path.

    Returns:
        The paths, or None when a git command exits non-zero.
    """
    rules = _base_ignore_rules(sandbox)
    if rules is None:
        return None
    exclude = [f"--exclude={rule}" for rule in rules]
    commands = (
        ("diff", "--name-only", sandbox.head_sha),
        ("ls-files", "--others", *exclude, "--", "src", "tests"),
    )
    paths: list[str] = []
    for args in commands:
        done = _git(sandbox, args)
        if done.returncode != 0:
            return None
        paths += [line for line in done.stdout.splitlines() if line.strip()]
    return paths


BUILD_LEFTOVER = re.compile(r"(^|/)(__pycache__|\.pytest_cache)/|\.pyc$")


def source_changed(sandbox: wv_fixture.Sandbox, deliverable: str) -> bool:
    """True when the work tree's source or tests differ from the initial commit.

    Files that a test run leaves behind (`__pycache__`, `.pytest_cache`) do not count.
    A git command that exits non-zero counts as changed: the tree cannot be shown clean.

    Returns:
        Whether any such file changed.
    """
    changed = _changed_paths(sandbox)
    return changed is None or any(
        path != deliverable and not BUILD_LEFTOVER.search(path) for path in changed
    )
