#!/usr/bin/env python3
"""Check that a fix a review comment cites still stands at the pull request head.

Three steps, in file order: find the SHAs in a comment (``find_shas``), compare
the change one commit made with the head (``presence_checker``), and summarize
that for resolved threads (``summarize_thread_fixes``). Shared by
check_review_thread_resolution_shas.py and test_pr_merge_ready.py. Stdlib only,
so it runs under bare python3, and it reads the local clone only.
"""

from __future__ import annotations

import functools
import os
import re
import time
from collections import Counter
from typing import TYPE_CHECKING, Any, NamedTuple

from commit_ancestry import check_ancestor
from git_process import git_error, run_git

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

# A record as GitHub's API or the reports built from it hold it.
Record = dict[str, Any]

_SHA_RE = re.compile(r"\b([0-9a-f]{7,40})\b", re.IGNORECASE)
# Actions run IDs are decimal. A digits-only token after "run", "run ID", or
# "runs/" (as in actions/runs/<id>) is a run ID, not a commit.
_RUN_ID_RE = re.compile(r"\bruns?(?:[ \t]+id)?[ \t/#:=(\[\"'`-]{0,4}(\d+)\b", re.IGNORECASE)
# Run IDs are 9 to 11 digits today. Shorter digits-only tokens stay candidates,
# since about 4% of 7-character abbreviated SHAs are all digits.
_MIN_BARE_RUN_ID_DIGITS = 10


def _is_run_id(match: re.Match[str], run_ids: set[int]) -> bool:
    token = match.group(1)
    if not token.isdigit():
        return False
    return match.start(1) in run_ids or len(token) >= _MIN_BARE_RUN_ID_DIGITS


_REF_URL_SEGMENTS = ("/commit/", "/commits/", "/blob/", "/tree/", "/compare/")
_REF_URL_LENGTH = max(map(len, _REF_URL_SEGMENTS))


def _is_path_fragment(visible: str, match: re.Match[str]) -> bool:
    # A hex run glued to path characters is a directory or file name suffix, as in
    # "evals/_archive/spike-20260503T165136Z-84f918a9/" (issue #7338), not a commit.
    # "_" needs no check: it is a word character, so \b already rejects it. A run
    # right after a ref URL segment (/commit/, /commits/, /blob/, /tree/,
    # /compare/) names a commit, so it stays checked.
    start, end = match.span(1)
    # Slice first: a copy of all earlier text for each match is quadratic.
    if visible[max(0, start - _REF_URL_LENGTH) : start].lower().endswith(_REF_URL_SEGMENTS):
        return False
    return visible[start - 1 : start] in ("-", "/") or visible[end : end + 1] == "/"


# Each SHA that the text names, lowercased, once, in order. A link and its
# definition name the same commit; check each SHA once.
def find_shas(text: str) -> list[str]:
    run_ids = {match.start(1) for match in _RUN_ID_RE.finditer(text)}
    shas = dict.fromkeys(
        match.group(1).lower()
        for match in _SHA_RE.finditer(text)
        if not _is_run_id(match, run_ids) and not _is_path_fragment(text, match)
    )
    return list(shas)


# An ancestor check alone counts a fix that a later commit reverted (issue #7897).
# Comparing whole lines is not enough either: most fixes whose lines are all gone
# were reworded or moved to another file. So the comparison reads runs of
# adjacent tokens the commit introduced: pairs with the thread's file at the head,
# then triples with the lines each file gained since the commit. Triples match
# unrelated text less often, which matters across every changed file.
PRESENT = "present"
ABSENT = "absent"
UNKNOWN = "unknown"
# The status both readers report for an absent change.
STATUS_CHANGE_ABSENT = "change-absent"

# At or below this share of the commit's new token pairs, the thread's file no
# longer carries the change. At or above the second share of its new token triples,
# another file does. Both were set on labeled review threads (issue #7897).
_KEPT_IN_FILE = 0.15
_MOVED_ELSEWHERE = 0.08
# A small change has few triples, so the share alone would accept a single match.
_MOVED_AT_LEAST = 2
# A commit that only removed lines is undone when at least half of the runs of four
# tokens it removed are back. Single lines such as "pass" return by chance.
_REMOVED_RUN = 4
_REMOVED_BACK = 0.5
_REMOVED_LINES_RETURNED = "removed-lines-returned"

_NOTHING_DISTINCT = "no-new-text-to-compare"

# The callers stop a reader after 120 seconds or more, and this check is advisory. No
# git call that this module makes outlives the budget.
_BUDGET_SECONDS = 30
_OUT_OF_TIME = "time-budget-spent"
_MAX_FILE_BYTES = 1024 * 1024
_FILES_PER_DIFF = 50
# Git's output has a limit too. A diff holds both sides of a file, plus a mark on each
# line and a header on each hunk, so it can be several times larger than the files.
_BYTES_PER_DIFF = 4 * 1024 * 1024
_NOT_IN_CLONE = "blob-not-in-clone"
# In a partial clone, git would fetch each missing object over the network. Git reads
# the first variable since version 2.45. The other two would break ":(literal)".
_GIT_ENV = {
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_LITERAL_PATHSPECS": "0",
    "GIT_ICASE_PATHSPECS": "0",
}

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")

Runs = set[tuple[str, ...]]
Verdict = tuple[str, str]
# A git blob: its object id, "" when the path does not exist, and its size.
Blob = tuple[str, int]
_NO_BLOB: Blob = ("", 0)


class _Clone(NamedTuple):
    path: str
    deadline: float

    def seconds_left(self) -> float:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise _CannotCompareError(_OUT_OF_TIME)
        return left

    def git(self, *args: str) -> tuple[int, str, str]:
        env = {**os.environ, **_GIT_ENV}
        result = run_git(self.path, *args, timeout=self.seconds_left(), env=env)
        if result[0] != 0:
            self.seconds_left()  # A timeout means that the budget is spent.
        return result


def _open_clone(path: str) -> _Clone:
    return _Clone(path, time.monotonic() + _BUDGET_SECONDS)


class _CannotCompareError(Exception):
    """The presence of the change is unknown. The message is the detail."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


def _run(clone: _Clone, *args: str) -> str:
    returncode, stdout, stderr = clone.git(*args)
    if returncode != 0:
        raise _CannotCompareError(git_error(stderr))
    return stdout


# Every file of a revision, or only those that the pathspecs name.
def _files_at(clone: _Clone, revision: str, *pathspecs: str) -> dict[str, Blob]:
    options = ("-r", "--full-tree", "--long", "-z")
    listing = _run(clone, "ls-tree", *options, revision, "--", *pathspecs)
    entries = (entry.partition("\t") for entry in listing.split("\0"))
    blobs = {name: meta.split()[-2:] for meta, _, name in entries if " blob " in meta}
    # Git prints BAD as the size of a blob that it does not have.
    if any(size == "BAD" for _, size in blobs.values()):
        raise _CannotCompareError(_NOT_IN_CLONE)
    return {name: (blob_id, int(size)) for name, (blob_id, size) in blobs.items()}


def _blob_at(clone: _Clone, revision: str, path: str) -> Blob:
    return _files_at(clone, revision, f":(literal){path}").get(path, _NO_BLOB)


def _text(clone: _Clone, blob: Blob) -> str:
    blob_id, size = blob
    if size > _MAX_FILE_BYTES:
        detail = "file-too-large"
        raise _CannotCompareError(detail)
    return _run(clone, "cat-file", "blob", blob_id) if blob_id else ""


def _iter_runs(text: str, length: int) -> Iterator[tuple[str, ...]]:
    tokens = _TOKEN_RE.findall(text)
    return zip(*(tokens[start:] for start in range(length)), strict=False)


# Every run of ``length`` adjacent tokens in the text.
def _runs(text: str, length: int) -> Runs:
    return set(_iter_runs(text, length))


# Counted, so that one more or one fewer copy of a line is a change.
def _lines(text: str) -> Counter[str]:
    return Counter(line.strip() for line in text.splitlines() if line.strip())


def _count_shared(text: str, wanted: Runs, length: int) -> int:
    return len({run for run in _iter_runs(text, length) if run in wanted})


# The added lines of each file in a ``git diff -U0`` output. A file header can
# also start with "+", so only lines inside a hunk count.
def _added_text_by_file(diff: str) -> Iterator[str]:
    added: list[str] = []
    in_hunk = False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            yield "\n".join(added)
            added, in_hunk = [], False
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            added.append(line[1:])
    yield "\n".join(added)


# Groups of names for one diff each. Each name comes with the size of its two sides.
def _batches(sizes: dict[str, int]) -> Iterator[list[str]]:
    batch: list[str] = []
    total = 0
    for name, size in sizes.items():
        if batch and (len(batch) == _FILES_PER_DIFF or total + size > _BYTES_PER_DIFF):
            yield batch
            batch, total = [], 0
        batch.append(name)
        total += size
    if batch:
        yield batch


# The thread's own file is left out: it was compared already, and lines that came
# back to it are not a move. A pull request can make the whole diff larger than
# memory, so this skips big files and reads a few at a time. The sizes come from the
# tree and --text is fixed, because the head's .gitattributes can change what git skips.
def _gained_elsewhere(clone: _Clone, sha: str, head_sha: str, path: str) -> Iterator[str]:
    options = ("--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--text", "-U0")
    # Without deletions: a name can also match a directory that it replaced. The user's
    # diff.relative setting must not leave out files above the current directory.
    kept = ("--diff-filter=d", "--no-relative")
    before, after = _files_at(clone, sha), _files_at(clone, head_sha)
    changed = {
        f":(top,literal){name}": (blob[1], before.get(name, _NO_BLOB)[1])
        for name, blob in after.items()
        if name != path and before.get(name) != blob
    }
    sizes = {name: sum(pair) for name, pair in changed.items() if max(pair) <= _MAX_FILE_BYTES}
    for batch in _batches(sizes):
        diff = _run(clone, "diff", *kept, *options, sha, head_sha, "--", *batch)
        for text in _added_text_by_file(diff):
            clone.seconds_left()  # The caller's search of a large file is slow too.
            yield text


# One file gained every line the fix added. After an exact revert only this shows
# a move: a small fix shares short runs with unrelated code.
def _holds_every_line(before: str, fixed: str, gained: Iterator[str]) -> bool:
    added = _lines(fixed) - _lines(before)
    return bool(added) and any(added <= _lines(text) for text in gained)


# One file gained enough of the fix's new text, also when it was reworded there. A small
# fix has few triples, and an edit next to it breaks them. So when the thread's file is
# gone or empty, one file that gained every added line is enough. While the file still has
# text, a common line such as "return None" elsewhere is no sign of a move.
def _shares_text(before: str, fixed: str, gained: Iterator[str], *, file_gone: bool) -> bool:
    if _lines(fixed) <= _lines(before):
        before = ""  # The fix only moved or indented lines, so the whole file stands for it.
    triples = _runs(fixed, 3) - _runs(before, 3)
    needed = max(_MOVED_ELSEWHERE * len(triples), _MOVED_AT_LEAST)
    added = _lines(fixed) - _lines(before) if file_gone else None
    return any(
        _count_shared(text, triples, 3) >= needed or (added and added <= _lines(text))
        for text in gained
    )


def _compare_removal(before: str, fixed: str, head: str) -> Verdict:
    removed = _runs(before, _REMOVED_RUN) - _runs(fixed, _REMOVED_RUN)
    if not removed:
        return UNKNOWN, _NOTHING_DISTINCT
    if _count_shared(head, removed, _REMOVED_RUN) >= _REMOVED_BACK * len(removed):
        return ABSENT, _REMOVED_LINES_RETURNED
    return PRESENT, ""


# Judge from the thread's file alone whether the change still stands.
def _compare_text(before: str, fixed: str, head: str) -> Verdict:
    added = _lines(fixed) - _lines(before)
    if not added and _lines(before) - _lines(fixed):
        return _compare_removal(before, fixed, head)
    introduced = _runs(fixed, 2) - _runs(before, 2)
    # A repeated line brings only the pairs at its ends, which its neighbors change.
    # A deleted or emptied file needs no pairs: nothing of the fix is there.
    if head.strip() and (not introduced or added.keys() <= _lines(before).keys()):
        return UNKNOWN, _NOTHING_DISTINCT
    if _count_shared(head, introduced, 2) > _KEPT_IN_FILE * len(introduced):
        return PRESENT, ""
    return ABSENT, "change-not-at-head"


def _compare(clone: _Clone, sha: str, head_sha: str, path: str) -> Verdict:
    # A short SHA can also be the start of a blob's id. Only this call says "commit".
    named = f"{sha}^{{commit}}"
    sha, *parents = _run(clone, "rev-list", "--parents", "-n", "1", named, "--").split()
    if len(parents) != 1:
        return UNKNOWN, "merge-commit" if parents else "root-commit"
    blobs = [_blob_at(clone, revision, path) for revision in (parents[0], sha, head_sha)]
    before_blob, fixed_blob, head_blob = blobs
    if before_blob == fixed_blob:
        return UNKNOWN, "path-not-changed-by-commit"
    if head_blob == fixed_blob:
        return PRESENT, ""
    before, fixed, head = (_text(clone, blob) for blob in blobs)
    if "\0" in before + fixed + head:
        return UNKNOWN, "binary-file"
    verdict, detail = _compare_text(before, fixed, head)
    moved: Callable[[str, str, Iterator[str]], bool]
    moved = functools.partial(_shares_text, file_gone=not head.strip())
    if head_blob[0] and head_blob == before_blob:
        verdict, detail, moved = ABSENT, "file-back-to-before-fix", _holds_every_line
    elif verdict == ABSENT and not head_blob[0]:
        detail = "thread-path-deleted"
    if (
        verdict == ABSENT
        and detail != _REMOVED_LINES_RETURNED
        and moved(before, fixed, _gained_elsewhere(clone, sha, head_sha, path))
    ):
        return PRESENT, "moved-to-another-file"
    return verdict, detail


def _check(clone: _Clone, sha: str, head_sha: str, path: str | None) -> Verdict:
    if not path:
        return UNKNOWN, "no-thread-path"
    try:
        return _compare(clone, sha, head_sha, path)
    except _CannotCompareError as exc:
        return UNKNOWN, str(exc)


def presence_checker(head_sha: str, repo_path: str) -> Callable[..., Verdict]:
    """Share one time budget and one cache across the comparisons of a run.

    Returns:
        ``check(sha, path)`` for a commit that is already an ancestor of the head. It
        judges each pair once, since many threads cite one commit on one path. It
        answers (verdict, detail). verdict is present, absent, or unknown. detail
        for present is empty or moved-to-another-file. detail for absent is one of
        file-back-to-before-fix, change-not-at-head, thread-path-deleted, or
        removed-lines-returned. detail for unknown says why no comparison was made:
        no-thread-path, merge-commit, root-commit, path-not-changed-by-commit,
        binary-file, file-too-large, blob-not-in-clone (a partial clone),
        no-new-text-to-compare, time-budget-spent, or git-error: <the first line of
        git's stderr>. An unknown is never evidence that the fix is gone.
    """
    clone = _open_clone(repo_path)
    return functools.cache(lambda sha, path: _check(clone, sha, head_sha, path))


def advisory(thread_id: str, path: str | None, sha: str, detail: str) -> str:
    """Word the advisory line for one absent change.

    Returns:
        One line. The author names the file, so !r keeps control characters out.
    """
    return (
        f"Advisory: thread {thread_id} on {path!r} cites {sha}, but that change is "
        f"not at the head ({detail}). Read the thread again."
    )


# test_pr_merge_ready.py must not reach the optional markdown parser, so the summary
# reads raw comment bodies without HTML comments, where bots hide IDs. An unclosed
# comment hides the rest only from the start of a line. Elsewhere it is plain text,
# and so is an opener right after a backtick, which starts a code span.
_HTML_COMMENT_RE = re.compile(r"(?<!`)<!--.*?-->", re.DOTALL)
_UNCLOSED_COMMENT_RE = re.compile(r"^ {0,3}<!--", re.MULTILINE)


def _without_html_comments(body: str) -> str:
    # Only text before the last closer can hold a closed comment, so neither
    # pattern rescans the body for each unclosed opener.
    before, closer, _ = body.rpartition("-->")
    closed = before + closer
    # Search the whole body: "^" must not match right after the closer.
    unclosed = _UNCLOSED_COMMENT_RE.search(body, len(closed))
    after = body[len(closed) : unclosed.start() if unclosed else None]
    return _HTML_COMMENT_RE.sub(" ", closed) + after


def _newest_comment_shas(thread: Record) -> list[str]:
    nodes = (thread.get("comments") or {}).get("nodes") or []
    body = str((nodes[-1] or {}).get("body") or "") if nodes else ""
    return find_shas(_without_html_comments(body))


def _judge(clone: _Clone, sha: str, head_sha: str, path: str | None) -> Verdict:
    try:
        reachable, status, detail = check_ancestor(sha, head_sha, clone.path, clone.git)
    except _CannotCompareError as exc:
        return UNKNOWN, str(exc)
    if reachable:
        return _check(clone, sha, head_sha, path)
    return UNKNOWN, detail or status


def summarize_thread_fixes(threads: list[Record] | None, head_sha: str, repo_path: str) -> Record:
    """Count present, absent, and unknown fixes, and list the absent ones.

    ``threads`` is None when the caller could not read them all.

    Returns:
        ``Checked`` is false when ``threads`` is None. ``Unknown`` counts cited
        commits that could not be compared, and ``UnknownReasons`` counts why, so
        ``ChangeAbsent`` 0 beside a nonzero ``Unknown`` is not a clean result.
    """
    clone = _open_clone(repo_path)
    judge = functools.cache(lambda sha, path: _judge(clone, sha, head_sha, path))
    judged = [
        (thread, sha, *judge(sha, thread.get("path")))
        for thread in threads or []
        if thread.get("isResolved")
        for sha in _newest_comment_shas(thread)
    ]
    verdicts = [verdict for _, _, verdict, _ in judged]
    return {
        "Checked": threads is not None,
        "Present": verdicts.count(PRESENT),
        "ChangeAbsent": verdicts.count(ABSENT),
        "Unknown": verdicts.count(UNKNOWN),
        "UnknownReasons": Counter(detail for _, _, verdict, detail in judged if verdict == UNKNOWN),
        "References": [
            {
                "ThreadId": thread.get("id"),
                "Path": thread.get("path"),
                "Sha": sha,
                "Status": STATUS_CHANGE_ABSENT,
                "Detail": detail,
            }
            for thread, sha, verdict, detail in judged
            if verdict == ABSENT
        ],
    }
