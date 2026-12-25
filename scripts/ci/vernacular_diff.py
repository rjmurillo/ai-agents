#!/usr/bin/env python3
"""Read the prose a pull request changes, for the vernacular gate.

Issue #8342. The text comes from the pull request, so nothing in it may steer the scan.
Git prints each file whole, and this module counts the lines of each hunk. An added line
that looks like a diff header therefore stays text. Git reads each file as text, so a
``.gitattributes`` entry cannot hide one.

Generated copies are out of scope: the fix belongs in the source, which is scanned.
``evals/`` and ``tests/`` hold sample text, so their README files are skipped too.

Stdlib only: CI runs it with a bare ``python3``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from scripts.ci.diff_line_scope import DIFF_ADDED_FILE_RE, unquote_diff_path
from scripts.ci.vernacular_rules import EXIT_CONFIG, VernacularError
from scripts.maintenance.prune_branch_config import GitError, run_git

SUFFIXES = (".md", ".tmpl", ".mustache")

_TEMPLATES = "templates/skills/"
_TEMPLATE_SUFFIX = ".SKILL.md.tmpl"
_SKIPPED_PREFIXES = (
    # Rendered or mirrored from templates/ and src/claude/ by build_all.py.
    ".claude/rules/",
    ".github/agents/",
    ".github/instructions/",
    ".project-toolkit/architecture/README.md",
    "docs/agent-catalog.md",
    "src/claude/agents/",
    "src/claude/rules/",
    "src/codex/",
    "src/copilot-cli/agents/",
    "src/copilot-cli/instructions/",
    "src/copilot-cli/skills/",
    "src/cursor/",
    "src/hermes/project-toolkit-",
    "src/muse/agents/",
    "src/muse/skills/",
    # Sample text, archives, and vendored files.
    ".agents/archive/",
    "evals/",
    "node_modules/",
    "tests/",
)
_BYTE_ORDER_MARK = "\ufeff"
_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
# More context than any file has lines, so a diff holds each file whole.
_WHOLE_FILE = "--unified=1000000000"


class Change(NamedTuple):
    """One changed file: its new text and the 1-based numbers of its changed lines."""

    path: str
    text: str
    lines: set[int]


def one_line(text: str) -> str:
    """Escape *text* so that it cannot start a workflow command inside a printed line.

    Returns:
        The text on one line. GitHub reads ``::name`` at the start of a line only, but
        it reads the older ``##[name]`` form anywhere.
    """
    return text.replace("\r", "\\r").replace("\n", "\\n").replace("##[", "#\\x23[")


def _git(root: Path, *args: str) -> str:
    try:
        result = run_git(root, *args)
    except GitError as exc:
        raise VernacularError(EXIT_CONFIG, one_line(str(exc))) from exc
    if result.returncode:
        message = f"git {args[0]} failed: {one_line(result.stderr.strip())}"
        raise VernacularError(EXIT_CONFIG, message)
    return result.stdout


def _new_name(header: str) -> str | None:
    # The exact name. `file_header_path` strips spaces and turns a backslash into a slash,
    # so `tests\a.md` would pass for a sample. Git ends a name that has a space with a tab.
    name = unquote_diff_path(header.removesuffix("\t"))
    return None if name == "/dev/null" else name.removeprefix("b/")


def _source(line: str) -> str:
    # The scanner splits a line at a lone carriage return, and git does not.
    return line.removesuffix("\r").replace("\r", " ")


def parse_whole_files(diff: str) -> list[Change]:
    """Read each file from a diff that shows it whole.

    Returns:
        One change for each file that has a hunk and still exists.
    """
    changes: list[Change] = []
    path: str | None = None
    lines: list[str] = []
    changed: set[int] = set()
    old = new = 0
    for line in diff.split("\n"):
        header, hunk = DIFF_ADDED_FILE_RE.match(line), _HUNK.match(line)
        if old or new:
            mark = line[:1]
            if mark == "\\":
                continue
            if mark != "+":
                old -= 1
            if mark != "-":
                new -= 1
                lines.append(_source(line[1:]))
            if mark == "+":
                changed.add(len(lines))
            if not (old or new) and path is not None:
                changes.append(
                    Change(path, "\n".join(lines).removeprefix(_BYTE_ORDER_MARK), changed)
                )
        elif header:
            path, lines, changed = _new_name(header["path"]), [], set()
        elif hunk:
            old, new = (int(count or 1) for count in hunk.groups())
    return changes


def _diff(root: Path, *args: str) -> bytes:
    # A file keeps the carriage returns that a text-mode pipe would turn into newlines.
    with TemporaryDirectory() as folder:
        target = Path(folder) / "diff"
        _git(root, "diff", "--find-renames", f"--output={target}", *args)
        return target.read_bytes()


def _prose_paths(root: Path, commits: str) -> list[str]:
    # Each changed prose file, and its old name after a rename. Git sees a rename only
    # when it may read both names, and the old one can have any suffix.
    paths: list[str] = []
    fields = iter(os.fsdecode(_diff(root, "--name-status", "-z", commits)).split("\0"))
    while status := next(fields):
        names = [next(fields)]
        if status.startswith("R"):
            names.append(next(fields))
        if names[-1].lower().endswith(SUFFIXES):
            paths += names
    return paths


def read_changes(root: Path, base: str, head: str) -> list[Change]:
    """Read the prose files that *head* changed since it left *base*.

    Args:
        root: The checkout that holds both commits.
        base: The target branch.
        head: The commit to read.

    Returns:
        The files with an added or edited line, by path.
    """
    commits = f"{base}...{head}"
    paths = [f":(literal){path}" for path in _prose_paths(root, commits)]
    if not paths:
        return []
    options = ("--text", "--no-ext-diff", "--no-textconv", "--no-color")
    prefixes = ("--src-prefix=a/", "--dst-prefix=b/")
    raw = _diff(root, *options, *prefixes, _WHOLE_FILE, commits, "--", *paths)
    diff = raw.decode("utf-8", "replace")
    changes = [change for change in parse_whole_files(diff) if change.lines]
    return sorted(changes, key=lambda change: change.path)


def templated_skills(root: Path, head: str) -> set[str]:
    """Name the skills whose ``SKILL.md`` is rendered from a template at *head*.

    Returns:
        The skill names. The poster's checkout is the default branch, so the working
        tree does not hold a template that the pull request adds.
    """
    names = _git(root, "ls-tree", "--name-only", head, _TEMPLATES).splitlines()
    return {
        name.removeprefix(_TEMPLATES).removesuffix(_TEMPLATE_SUFFIX)
        for name in names
        if name.endswith(_TEMPLATE_SUFFIX)
    }


def in_scope(path: str, templated: set[str]) -> bool:
    """Decide whether *path* is authored prose rather than a copy or sample text.

    Args:
        path: The path from the repository root.
        templated: The names from :func:`templated_skills`.

    Returns:
        True when the gate scans the file.
    """
    if path.startswith(_SKIPPED_PREFIXES):
        return False
    match path.split("/"):
        case ["src", "vs-code-agents", name]:
            # One file there is written by hand: copilot-instructions.md.
            return not name.endswith(".agent.md")
        case [("src" | ".claude"), *_, "skills", name, "SKILL.md"]:
            return name not in templated
    return True
