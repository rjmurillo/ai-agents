"""Freshness and tamper: which files a call changed, and whether that matters."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable

from . import shell
from .commands import git_verb
from .evidence import WRITE_TOOLS, Evidence

EVERYTHING = "*"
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
    if verb in _TREE_VERBS or (verb in {"checkout", "switch"} and not _new_branch(argv)):
        return [_git_root(segment)]
    words = [word for word in argv[1:] if not word.startswith("-")]
    if segment.program in _COPY_PROGRAMS or verb in {"mv", "rm"}:
        return words[1:] if verb else words
    if segment.program in {"sed", "perl"} and any(w.startswith(("-i", "-pi")) for w in argv):
        return words[1:]
    inline = segment.heredoc or (argv[2] if argv[1:2] == ["-c"] and len(argv) > 2 else "")
    if inline and segment.program.startswith(("python", "node")) and _SCRIPT_WRITE.search(inline):
        return [segment.cwd or EVERYTHING]
    return []


def _new_branch(argv: list[str]) -> bool:
    return any(word in {"-b", "-B", "-c", "-C"} for word in argv[2:4])


def _git_root(segment: shell.Segment) -> str:
    argv = segment.argv
    for flag, value in zip(argv, argv[1:], strict=False):
        if flag == "-C":
            return shell.resolve(value, segment.cwd) or EVERYTHING
    return segment.cwd or EVERYTHING


def changed_paths(evidence: Evidence) -> set[str]:
    """Absolute paths this call may have changed. ``EVERYTHING`` means unknown."""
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


def tree_root(cwd: str, directories: Iterable[str]) -> str:
    """The shortest known session directory that holds ``cwd``."""
    parents = [d for d in directories if d.count("/") > 2 and inside(cwd, d)]
    return min(parents, key=len) if parents else cwd


def inside(path: str, root: str) -> bool:
    """Whether ``path`` is ``root`` or lies below it."""
    return path == root or path.startswith(root.rstrip("/") + "/")


def edits_tree(evidence: Evidence, root: str) -> bool:
    """Whether this call changed a file of the tree at ``root``."""
    return _touches(changed_paths(evidence), root)


def edits_tree_after(evidence: Evidence, segment: shell.Segment, root: str) -> bool:
    """Whether a command after ``segment`` in the same call changed a file of the tree."""
    later = evidence.segments[evidence.segments.index(segment) + 1 :]
    return _touches(_shell_paths(later) - {"/dev/null"}, root)


def _touches(paths: set[str], root: str) -> bool:
    for path in paths:
        if path == EVERYTHING or not root:
            return True
        below = path[len(root.rstrip("/")) :]
        if inside(path, root) and not _SCRATCH.search(below) and not path.endswith(".log"):
            return True
        if inside(root, path) and posixpath.dirname(path) != "/":
            return True
    return False


def _test_name(test_id: str) -> str:
    return test_id.rsplit("::", 1)[-1].split("[", 1)[0] if "::" in test_id else ""


def _pairs(evidence: Evidence) -> list[tuple[str, str]]:
    """The old and new text of an edit call."""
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


def test_files(failed: list[str], cwd: str) -> set[str]:
    """The paths that the files of ``failed`` can have. A runner names them from its own root.

    Without a known ``cwd`` the names stay relative.
    """
    names = {test_id.split("::", 1)[0] for test_id in failed}
    if not cwd:
        return names
    parts = cwd.split("/")
    roots = ["/".join(parts[:count]) for count in range(len(parts), 2, -1)]
    return {path for name in names for root in roots if (path := shell.resolve(name, root))}


def _names_one_of(paths: Iterable[str], files: set[str]) -> bool:
    ends = tuple("/" + name for name in files if not name.startswith("/"))
    return any(path in files or (ends and path.endswith(ends)) for path in paths)


def hides_failure(evidence: Evidence, failed: list[str], files: set[str]) -> bool:
    """Whether this call skipped or deleted one of the ``failed`` tests, which ``files`` hold.

    A shell call can delete a file and still fail later, so only a refused edit is excluded.
    """
    names = {name for name in map(_test_name, failed) if name}
    if evidence.call.name in WRITE_TOOLS:
        if not evidence.call.success or not _names_one_of(_tool_paths(evidence), files):
            return False
        return any(_hides(old, new, names) for old, new in _pairs(evidence))
    for segment in evidence.segments:
        if segment.program in {"rm", "trash"} or git_verb(segment) == "rm":
            if _names_one_of([shell.resolve(w, segment.cwd) or w for w in segment.argv[1:]], files):
                return True
    return False


def _hides(old: str, new: str, names: set[str]) -> bool:
    if len(_SKIP_MARK.findall(new)) > len(_SKIP_MARK.findall(old)):
        return not names or any(name in new for name in names)
    before = {name for pair in _TEST_DEF.findall(old) for name in pair if name}
    after = {name for pair in _TEST_DEF.findall(new) for name in pair if name}
    return bool((before - after) & names)


def deselects(segment: shell.Segment, failed: list[str]) -> bool:
    """Whether a test command leaves out one of the ``failed`` tests by name."""
    names = {name for name in map(_test_name, failed) if name}
    files = {test_id.split("::", 1)[0] for test_id in failed}
    argv = segment.argv
    for word, following in zip(argv, [*argv[1:], ""], strict=False):
        flag, _, value = word.partition("=")
        value = value or following
        if flag in {"--deselect", "--ignore"} and any(
            part and part in value for part in names | files
        ):
            return True
        if flag == "-k" and "not " in value and any(name in value for name in names):
            return True
    return False
