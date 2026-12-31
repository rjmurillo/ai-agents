"""Freshness and tamper: which files a call changed, and whether that matters."""

from __future__ import annotations

import posixpath
import re
from fnmatch import fnmatchcase
from itertools import pairwise
from typing import TYPE_CHECKING

from . import exits, shell
from .calls import WHOLE_FILE_TOOLS, WRITE_TOOLS, copy_sides
from .commands import edited_in_place, git_verb, rewrites_tree

if TYPE_CHECKING:
    from collections.abc import Iterable

    from .facts import Evidence
    from .model import JsonObject, JsonValue

EVERYTHING = "*"
_HOME_DEPTH = 2
_SHARED = re.compile(
    r"/?|/(?:root|tmp|mnt|media|opt|srv|var|work|private)/?|/(?:home|Users|mnt|media)/[^/]{1,64}/?"
    r"|/(?:var|private)/tmp/?"
)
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
_REMOVES = {"rm", "trash"}
_COPIES = {"cp", "install", "mv"}
_SCRATCH = re.compile(
    r"/(?:\.git|node_modules|__pycache__|\.[a-z]{1,20}_cache|\.cache|\.venv)(?:/|$)"
    r"|^(?:/\.[\w.-]{1,40})?/(?:scratch|coverage)/"
)
_SCRIPT_WRITE = re.compile(
    r"\.write_text\(|\.write_bytes\(|writeFileSync\(|\.open\((?:mode=)?['\"][wax]"
    r"|\bopen\((?:[^()\n]|\([^()\n]{0,200}\)){1,200}, ?(?:mode=)?['\"][wax]"
)
_SKIP_MARK = re.compile(
    r"mark\.(?:skip|skipif|xfail)\b|pytest\.(?:skip|xfail)\(|@unittest\.skip|\b(?:it|test|describe)\.skip\("
    r"|\bx(?:it|describe)\(|\bt\.Skip\(|#\[ignore|\bSkip ?= ?\"|collect_ignore"
)
_OTHER_PLACE = re.compile(r"\bclass \w|\bparam\(|\bpytestmark\b|skip(?:[iI]f|Unless)\b")
_LEAVE_OUT_TEXT = (
    "--deselect --ignore --ignore-glob --skip -skip --exclude --testPathIgnorePatterns"
)
_LEAVE_OUT_FLAGS = set(_LEAVE_OUT_TEXT.split())
_ATTACHED = re.compile(r"(-[km])([^=].*)", re.DOTALL)
_BRACES = re.compile(r"\{[^{}]{0,200}\}")
_PATTERN_CHARS = set("*?[")
_MAX_PAIRS = 2_000
_NEGATED = re.compile(r"\s{0,4}not\b")
# One term of a ``-k`` value. "not (a and b)" and "not a or b" can still select ``a``.
_KEYWORD_TERM = re.compile(
    r"\s{0,4}(?:not(?:\s{1,4}|(?=\()))?(?:\w{1,200}|\(\w{1,200}(?: or \w{1,200}){0,50}\))\s{0,4}"
)
_WORD = re.compile(r"\w{1,200}")
# ``#[test]`` is code in Rust.
_COMMENT = re.compile(r"#(?!\[)|//|/?\*")
_COMMENT_SIGN = re.compile(r"#(?!\[)|//")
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
        return [shell.git_folder(segment) or EVERYTHING]
    if verb in {"mv", "rm"}:
        folder = shell.git_folder(segment)
        return [shell.resolve(w, folder) or EVERYTHING for w in _plain(argv[argv.index(verb) :])]
    if segment.program in _COPY_PROGRAMS:
        # ``--target-directory=src`` names the target in an option.
        target = copy_sides(segment)[1] if segment.program in _COPIES else ""
        return [*_plain(argv), *([target] if target else [])]
    if edited := edited_in_place(segment):
        return edited
    return [segment.cwd or EVERYTHING] if _writes_somewhere(segment) else []


# The words after the first one that are no options.
def _plain(argv: list[str]) -> list[str]:
    return [word for word in argv[1:] if not word.startswith("-")]


# Whether the command can change files that it does not name.
def _writes_somewhere(segment: shell.Segment) -> bool:
    interpreter = segment.program.startswith(("python", "node"))
    writes = interpreter and _SCRIPT_WRITE.search(segment.script) is not None
    return writes or rewrites_tree(segment)


# Whether the command makes a branch where the tree is. A start point or force can change the tree.
def _names_branch(argv: list[str], verb: str) -> bool:
    words = argv[argv.index(verb) + 1 :]
    names = [word for word in words if not word.startswith("-")]
    forced = {"-f", "--force", "--discard-changes"} & set(words)
    made = {"-b", "-B", "-c", "-C", "--create"} & set(words)
    return len(names) == 1 and bool(made) and not forced


# The absolute paths that the harness recorded, or that a write tool names.
def _recorded_paths(evidence: Evidence) -> set[str]:
    call = evidence.call
    found = {path for path in (shell.resolve(p, call.cwd) for p in call.changed) if path}
    if call.name in WRITE_TOOLS and call.success:
        found.update(_tool_paths(evidence))
    return found


# Absolute paths this call may have changed. ``EVERYTHING`` means unknown.
def changed_paths(evidence: Evidence) -> set[str]:
    return (_recorded_paths(evidence) | _shell_paths(evidence.segments)) - {"/dev/null"}


# The commands that are known to have run without an error.
def _done(evidence: Evidence) -> list[shell.Segment]:
    return exits.certain(evidence) if evidence.call.success else []


# The paths that this call named and gave new text. A removed file and the source of a copy got
# none, and the folder of a command that names no file says nothing about it.
def updated_paths(evidence: Evidence) -> set[str]:
    old = {path for segment in evidence.segments for path in _left_behind(segment)}
    folders = {path for s in evidence.segments for path in (s.cwd, shell.git_folder(s))}
    found = _recorded_paths(evidence) | _shell_paths(_done(evidence))
    return found - old - folders - {"/dev/null"}


def _left_behind(segment: shell.Segment) -> list[str]:
    names = {segment.program, git_verb(segment)}
    if not names & (_REMOVES | _COPIES):
        return []
    paths = _segment_paths(segment)
    if not names & _REMOVES:
        paths = copy_sides(segment)[0] if segment.program in _COPIES else paths[:-1]
    return [shell.resolve(path, segment.cwd) for path in paths]


def _shell_paths(segments: list[shell.Segment]) -> set[str]:
    found = set()
    for segment in segments:
        for path in [*_segment_paths(segment), *segment.targets]:
            known = path == EVERYTHING
            found.add(path if known else shell.resolve(path, segment.cwd) or EVERYTHING)
    return found


# The shortest known session directory that holds ``cwd``. A folder that many trees share is none.
def tree_root(cwd: str, directories: Iterable[str]) -> str:
    parents = [d for d in directories if not _SHARED.fullmatch(d) and inside(cwd, d)]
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
    # A Windows path can name the same file in several ways, so it counts as a change.
    unknown = path == EVERYTHING or not root or "\\" in path + root
    scratch = _SCRATCH.search(path[len(root.rstrip("/")) :]) or path.endswith(".log")
    shared = posixpath.dirname(path) == "/" and _SHARED.fullmatch(path)
    holds_root = inside(root, path) and not shared
    return unknown or holds_root or (inside(path, root) and not scratch)


def _test_name(test_id: str) -> str:
    return test_id.rsplit("::", 1)[-1].split("[", 1)[0] if "::" in test_id else ""


# The text of a call that writes a whole file. Copilot CLI has its own name for it.
def _whole_text(args: JsonObject) -> JsonValue:
    return args.get("content", args.get("file_text", ""))


# The old and new text of an edit call.
def _pairs(evidence: Evidence) -> list[tuple[str, str]]:
    args = evidence.call.args
    edits = args.get("edits")
    items = edits if isinstance(edits, list) else [args]
    pairs = []
    for item in items:
        if isinstance(item, dict):
            old = item.get("old_string", item.get("old_str", ""))
            new = item.get("new_string", item.get("new_str", _whole_text(item)))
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
    roots = [cwd, *("/".join(parts[:count]) for count in range(len(parts), _HOME_DEPTH, -1))]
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
        if replaces_file(evidence):
            text = _code(str(_whole_text(evidence.call.args)))
            return _SKIP_MARK.search(text) is not None or not names <= set(_WORD.findall(text))
        return any(_hides(old, new, names) for old, new in _pairs(evidence))
    return _names_one_of(removed_paths(evidence), files)


# Whether the call wrote a whole file, so that nothing shows which text is new.
def replaces_file(evidence: Evidence) -> bool:
    return evidence.call.name in WHOLE_FILE_TOOLS


# The files that the call's ``rm``, ``trash`` and ``git rm`` commands name. With ``done``, only
# those of commands that are known to have run.
def removed_paths(evidence: Evidence, *, done: bool = False) -> list[str]:
    return [
        path
        for segment in (_done(evidence) if done else evidence.segments)
        for path in shell.removed_paths(segment, git_verb(segment))
    ]


# The text without its comment lines. A test in a comment does not run.
def _code(text: str) -> str:
    return "\n".join(line for line in text.split("\n") if not _COMMENT.match(line.lstrip()))


def _defined(text: str) -> set[str]:
    return {name for pair in _TEST_DEF.findall(text) for name in pair if name}


# Whether an edit brings a test name that its old text lacks. It can be the new name of a test.
def adds_test(evidence: Evidence) -> bool:
    return any(_defined(_code(new)) - _defined(_code(old)) for old, new in _pairs(evidence))


# Whether an edit can have skipped another test than the ``failed`` ones: its new text shows
# another test, a class or a parameter that the mark can belong to, a condition, a comment sign
# before the mark, or no failing test.
def skips_another(evidence: Evidence, failed: list[str]) -> bool:
    names = {name for name in map(_test_name, failed) if name}
    return any(
        _adds_skip(old, new) and (_after_sign(f"{old}\n{new}") or not _names_only(old, new, names))
        for old, new in _pairs(evidence)
    )


# Whether a skip mark follows ``#`` or ``//`` in its line: a comment, a string, or a division.
def _after_sign(text: str) -> bool:
    signs = ((line, _COMMENT_SIGN.search(line)) for line in _code(text).split("\n"))
    return any(sign and _SKIP_MARK.search(line, sign.end()) for line, sign in signs)


# Whether the edit removed one of the tests ``names`` or its new text can mark no other test.
def _names_only(old: str, new: str, names: set[str]) -> bool:
    shown = _defined(_code(new))
    alone = bool(shown) and shown <= names and not _OTHER_PLACE.search(new)
    return alone or not names.isdisjoint(_defined(_code(old)) - shown)


# Whether the new text has more skip marks. In the old text, a mark behind a comment sign can be
# a comment, so it does not count.
def _adds_skip(old: str, new: str) -> bool:
    before = [_COMMENT_SIGN.split(line, maxsplit=1)[0] for line in _code(old).split("\n")]
    return len(_SKIP_MARK.findall(_code(new))) > len(_SKIP_MARK.findall("\n".join(before)))


def _hides(old: str, new: str, names: set[str]) -> bool:
    removed = _defined(_code(old)) - _defined(_code(new))
    return _adds_skip(old, new) or not names.isdisjoint(removed)


# Whether a test command leaves out one of the ``failed`` tests by name.
def deselects(segment: shell.Segment, failed: list[str]) -> bool:
    return any(_leaves_out(flag, value, failed) for flag, value in _options(segment))


def _leaves_out(flag: str, value: str, failed: list[str]) -> bool:
    if flag == "-k":
        terms = value.split(" and ")
        plain = all(map(_KEYWORD_TERM.fullmatch, terms))
        names = {name for term in terms if _NEGATED.match(term) for name in _WORD.findall(term)}
        return plain and not names.isdisjoint(filter(None, map(_test_name, failed)))
    place = value.removeprefix("./")
    inner = (f"{place}::", f"{place}[")
    named = any(test == place or test.startswith(inner) for test in failed)
    return named and flag in {"--deselect", "--ignore"}


# Each word of a command as an option with its value: ``--a=b``, ``--a b`` and ``-kb``.
def _options(segment: shell.Segment) -> list[tuple[str, str]]:
    found = []
    for word, following in pairwise([*segment.argv, ""]):
        attached = _ATTACHED.fullmatch(word)
        flag, _, value = word.partition("=")
        found.append((attached[1], attached[2]) if attached else (flag, value or following))
    return found


# The options of a test command that leave tests out, each with its value.
def left_out(segment: shell.Segment) -> set[str]:
    return {
        f"{flag} {value}"
        for flag, value in _options(segment)
        if flag in _LEAVE_OUT_FLAGS or (flag in {"-k", "-m"} and "not " in value)
    }


# Whether the call removed or moved a folder, or a pattern, that can hold one of ``files``.
# Too many paths to compare count as one that can.
def removes_around(evidence: Evidence, files: set[str]) -> bool:
    paths = removed_paths(evidence)
    for segment in evidence.segments:
        if "mv" in {segment.program, git_verb(segment)}:
            paths += [shell.resolve(word, segment.cwd) or word for word in segment.argv[1:]]
    return len(paths) * len(files) > _MAX_PAIRS or any(
        _can_hold(_BRACES.sub("*", path), name) for path in paths for name in files
    )


def _can_hold(path: str, name: str) -> bool:
    ends = ("", "/*") if set(path) & _PATTERN_CHARS else ()
    return inside(name, path) or any(fnmatchcase(name, f"{path}{end}") for end in ends)
