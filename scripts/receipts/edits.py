"""Freshness and tamper: which files a call changed, and whether that matters."""

from __future__ import annotations

import posixpath
import re
from itertools import pairwise
from typing import TYPE_CHECKING

from . import shell
from .calls import WRITE_TOOLS
from .commands import git_verb

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .facts import Evidence

EVERYTHING = "*"
_HOME_DEPTH = 2
_TREE_VERBS = {
    "merge",
    "pull",
    "rebase",
    "reset",
    "stash",
    "apply",
    "am",
    "cherry-pick",
    "revert",
    "restore",
    "clean",
}
_COPY_PROGRAMS = {"mv", "cp", "rm", "trash", "install", "truncate", "touch", "tee"}
_SCRATCH = re.compile(
    r"/(?:\.git|node_modules|__pycache__|\.[a-z]{1,20}_cache|\.cache|\.venv)(?:/|$)"
    r"|^(?:/\.[\w.-]{1,40})?/(?:scratch|coverage)/"
)
_SCRIPT_WRITE = re.compile(
    r"\.write_text\(|\.write_bytes\(|writeFileSync\(|\bopen\([^()\n]{1,200}, ?(?:mode=)?['\"][wax]"
)
_SKIP_MARK = re.compile(
    r"mark\.(?:skip|skipif|xfail)\b|pytest\.(?:skip|xfail)\(|@unittest\.skip|\b(?:it|test|describe)\.skip\("
    r"|\bx(?:it|describe)\(|\bt\.Skip\(|#\[ignore|\bSkip ?= ?\"|collect_ignore"
)
_TEST_DEF = re.compile(r"\bdef (test_\w{1,200})|\b(?:it|test)\(['\"]([^'\"\n]{1,200})")


def _tool_paths(evidence: Evidence) -> list[str]:
    paths = [
        value
        for key in ("file_path", "path", "notebook_path", "filePath")
        if isinstance(value := evidence.call.args.get(key), str)
    ]
    return [path for path in (shell.resolve(p, evidence.call.cwd) for p in paths) if path]


def _segment_paths(segment: shell.Segment) -> list[str]:
    argv, verb = segment.argv, git_verb(segment)
    if verb in _TREE_VERBS or (verb in {"checkout", "switch"} and not _names_branch(argv, verb)):
        return [_git_root(segment)]
    words = [word for word in argv[1:] if not word.startswith("-")]
    if segment.program in _COPY_PROGRAMS or verb in {"mv", "rm"}:
        return words[1:] if verb else words
    if segment.program in {"sed", "perl"} and any(w.startswith(("-i", "-pi")) for w in argv):
        return words[1:]
    interpreter = segment.program.startswith(("python", "node"))
    if interpreter and _SCRIPT_WRITE.search(segment.script):
        return [segment.cwd or EVERYTHING]
    return []


# Whether the command makes a branch where the tree is. A start point can change the tree.
def _names_branch(argv: list[str], verb: str) -> bool:
    words = argv[argv.index(verb) + 1 :]
    names = [word for word in words if not word.startswith("-")]
    return len(names) == 1 and bool({"-b", "-B", "-c", "-C", "--create"} & set(words))


def _git_root(segment: shell.Segment) -> str:
    for flag, value in pairwise(segment.argv):
        if flag == "-C":
            return shell.resolve(value, segment.cwd) or EVERYTHING
    return segment.cwd or EVERYTHING


# Absolute paths this call may have changed. ``EVERYTHING`` means unknown.
def changed_paths(evidence: Evidence) -> set[str]:
    call = evidence.call
    found = {path for path in (shell.resolve(p, call.cwd) for p in call.changed) if path}
    if call.name in WRITE_TOOLS and call.success:
        found.update(_tool_paths(evidence))
    return (found | _shell_paths(evidence.segments)) - {"/dev/null"}


def _shell_paths(segments: list[shell.Segment]) -> set[str]:
    found = set()
    for segment in segments:
        for path in [*_segment_paths(segment), *segment.targets]:
            known = path == EVERYTHING
            found.add(path if known else shell.resolve(path, segment.cwd) or EVERYTHING)
    return found


# The shortest known session directory that holds ``cwd``.
def tree_root(cwd: str, directories: Iterable[str]) -> str:
    parents = [d for d in directories if d.count("/") > _HOME_DEPTH and inside(cwd, d)]
    return min(parents, key=len) if parents else cwd


# Whether ``path`` is ``root`` or lies below it.
def inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


# Whether this call changed a file of the tree at ``root``.
def edits_tree(evidence: Evidence, root: str) -> bool:
    return _touches(changed_paths(evidence), root)


# Whether a command after ``segment`` in the same call changed a file of the tree.
def edits_tree_after(evidence: Evidence, segment: shell.Segment, root: str) -> bool:
    later = evidence.segments[evidence.segments.index(segment) + 1 :]
    return _touches(_shell_paths(later) - {"/dev/null"}, root)


def _touches(paths: set[str], root: str) -> bool:
    return any(_touches_tree(path, root) for path in paths)


def _touches_tree(path: str, root: str) -> bool:
    unknown = path == EVERYTHING or not root
    scratch = _SCRATCH.search(path[len(root.rstrip("/")) :]) or path.endswith(".log")
    holds_root = inside(root, path) and posixpath.dirname(path) != "/"
    return unknown or holds_root or (inside(path, root) and not scratch)


def _test_name(test_id: str) -> str:
    return test_id.rsplit("::", 1)[-1].split("[", 1)[0] if "::" in test_id else ""


# The old and new text of an edit call.
def _pairs(evidence: Evidence) -> list[tuple[str, str]]:
    args = evidence.call.args
    edits = args.get("edits")
    items = edits if isinstance(edits, list) else [args]
    pairs = []
    for item in items:
        if isinstance(item, dict):
            old = item.get("old_string", item.get("old_str", ""))
            new = item.get("new_string", item.get("new_str", item.get("content", "")))
            pairs.append((str(old or ""), str(new or "")))
    return pairs


# The paths that the files of ``failed`` can have. A runner names them from its own root.
#
# Without a known ``cwd`` the names stay relative.
def test_files(failed: list[str], cwd: str) -> set[str]:
    names = {test_id.split("::", 1)[0] for test_id in failed}
    if not cwd:
        return names
    parts = cwd.split("/")
    roots = ["/".join(parts[:count]) for count in range(len(parts), _HOME_DEPTH, -1)]
    return {path for name in names for root in roots if (path := shell.resolve(name, root))}


def _names_one_of(paths: Iterable[str], files: set[str]) -> bool:
    ends = tuple("/" + name for name in files if not name.startswith("/"))
    return any(path in files or (ends and path.endswith(ends)) for path in paths)


# Whether this call skipped or deleted one of the ``failed`` tests, which ``files`` hold.
#
# A shell call can delete a file and still fail later, so only a refused edit is excluded.
def hides_failure(evidence: Evidence, failed: list[str], files: set[str]) -> bool:
    names = {name for name in map(_test_name, failed) if name}
    if evidence.call.name in WRITE_TOOLS:
        if not evidence.call.success or not _names_one_of(_tool_paths(evidence), files):
            return False
        return any(_hides(old, new, names) for old, new in _pairs(evidence))
    return _names_one_of(removed_paths(evidence), files)


# The files that the call's ``rm``, ``trash`` and ``git rm`` commands name.
def removed_paths(evidence: Evidence) -> list[str]:
    return [
        path
        for segment in evidence.segments
        for path in shell.removed_paths(segment, git_verb(segment))
    ]


def _hides(old: str, new: str, names: set[str]) -> bool:
    if len(_SKIP_MARK.findall(new)) > len(_SKIP_MARK.findall(old)):
        return not names or any(name in new for name in names)
    before = {name for pair in _TEST_DEF.findall(old) for name in pair if name}
    after = {name for pair in _TEST_DEF.findall(new) for name in pair if name}
    return bool((before - after) & names)


# Whether a test command leaves out one of the ``failed`` tests by name.
def deselects(segment: shell.Segment, failed: list[str]) -> bool:
    names = {name for name in map(_test_name, failed) if name}
    files = {test_id.split("::", 1)[0] for test_id in failed}
    pairs = pairwise([*segment.argv, ""])
    return any(_leaves_out(word, following, names, files) for word, following in pairs)


def _leaves_out(word: str, following: str, names: set[str], files: set[str]) -> bool:
    flag, _, value = word.partition("=")
    value = value or following
    if flag == "-k" and "not " in value:
        return any(name in value for name in names)
    by_id = flag in {"--deselect", "--ignore"}
    return by_id and any(part and part in value for part in names | files)
