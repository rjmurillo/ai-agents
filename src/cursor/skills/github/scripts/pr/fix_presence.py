#!/usr/bin/env python3
"""Check that a fix a review comment cites still stands at the pull request head.

Three steps, in file order: find the SHAs in a comment (``find_shas``), compare
the change one commit made with the head (``check_fix_present``), and summarize
that for resolved threads (``summarize_thread_fixes``). Shared by
check_review_thread_resolution_shas.py and test_pr_merge_ready.py. Stdlib only,
so it runs under bare python3, and it reads the local clone only.
"""

from __future__ import annotations

import functools
import re
import time
from collections import Counter
from typing import TYPE_CHECKING, Any

from commit_ancestry import check_ancestor, git_error, run_git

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


def _is_path_fragment(visible: str, match: re.Match[str]) -> bool:
    # A hex run glued to path characters is a directory or file name suffix, as in
    # "evals/_archive/spike-20260503T165136Z-84f918a9/" (issue #7338), not a commit.
    # "_" needs no check: it is a word character, so \b already rejects it. A run
    # right after a ref URL segment (/commit/, /commits/, /blob/, /tree/,
    # /compare/) names a commit, so it stays checked.
    start, end = match.span(1)
    if visible[:start].lower().endswith(_REF_URL_SEGMENTS):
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
# were reworded or moved to another file. So check_fix_present compares runs of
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
# A commit that only removed lines is undone when most of them are back.
_REMOVED_LINES_BACK = 0.5
_REMOVED_LINES_RETURNED = "removed-lines-returned"

# The callers stop a reader after 120 seconds or more, and this check is advisory.
# After the budget no new comparison starts, so one git timeout can follow it.
_BUDGET_SECONDS = 30
_MAX_FILE_BYTES = 1024 * 1024

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")

Runs = set[tuple[str, ...]]
Verdict = tuple[str, str]
# A git blob: its object id, "" when the path does not exist, and its size.
Blob = tuple[str, int]


class _CannotCompareError(Exception):
    """The presence of the change is unknown. The message is the detail."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


def _run(repo_path: str, *args: str) -> str:
    returncode, stdout, stderr = run_git(repo_path, *args)
    if returncode != 0:
        raise _CannotCompareError(git_error(stderr))
    return stdout


def _blob_at(repo_path: str, revision: str, path: str) -> Blob:
    listing = _run(
        repo_path,
        *("--literal-pathspecs", "ls-tree", "--full-tree", "--long", "-z", revision, "--", path),
    )
    for entry in listing.split("\0"):
        meta, _, name = entry.partition("\t")
        if name == path and " blob " in meta:
            blob_id, size = meta.split()[-2:]
            return blob_id, int(size)
    return "", 0


def _text(repo_path: str, blob: Blob) -> str:
    blob_id, size = blob
    if size > _MAX_FILE_BYTES:
        detail = "file-too-large"
        raise _CannotCompareError(detail)
    return _run(repo_path, "cat-file", "blob", blob_id) if blob_id else ""


def _iter_runs(text: str, length: int) -> Iterator[tuple[str, ...]]:
    tokens = _TOKEN_RE.findall(text)
    return zip(*(tokens[start:] for start in range(length)), strict=False)


# Every run of ``length`` adjacent tokens in the text.
def _runs(text: str, length: int) -> Runs:
    return set(_iter_runs(text, length))


# Counted, so that one more or one fewer copy of a line is a change.
def _lines(text: str) -> Counter[str]:
    return Counter(line.strip() for line in text.splitlines() if line.strip())


# The added lines of each file in a ``git diff -U0`` output. A file header can
# also start with "+", so only lines inside a hunk count.
def _added_text_by_file(diff: str) -> Iterator[str]:
    added: list[str] = []
    in_hunk = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            yield "\n".join(added)
            added, in_hunk = [], False
        elif line.startswith("@@"):
            in_hunk = True
        elif in_hunk and line.startswith("+"):
            added.append(line[1:])
    yield "\n".join(added)


# The thread's own file is left out: it was compared already, and lines that came
# back to it are not a move. git skips a file over the size limit as binary.
def _gained_elsewhere(repo_path: str, sha: str, head_sha: str, path: str) -> Iterator[str]:
    diff = _run(
        repo_path,
        *("-c", f"core.bigFileThreshold={_MAX_FILE_BYTES}"),
        *("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0"),
        *(sha, head_sha, "--", ":(top)", f":(top,exclude,literal){path}"),
    )
    return _added_text_by_file(diff)


# One file gained enough of the fix's new text, also when it was reworded there.
def _shares_text(before: str, fixed: str, gained: Iterator[str]) -> bool:
    triples = _runs(fixed, 3) - _runs(before, 3)
    needed = max(_MOVED_ELSEWHERE * len(triples), _MOVED_AT_LEAST)
    return any(
        len({run for run in _iter_runs(text, 3) if run in triples}) >= needed for text in gained
    )


# One file gained every line the fix added. After an exact revert only this shows
# a move: a small fix shares short runs with unrelated code.
def _holds_every_line(before: str, fixed: str, gained: Iterator[str]) -> bool:
    added = _lines(fixed) - _lines(before)
    return bool(added) and any(added <= _lines(text) for text in gained)


def _removal_undone(before: str, fixed: str, head: str) -> bool:
    removed = _lines(before) - _lines(fixed)
    returned = removed & (_lines(head) - _lines(fixed))
    return returned.total() >= _REMOVED_LINES_BACK * removed.total()


# Judge from the thread's file alone whether the change still stands.
def _compare_text(before: str, fixed: str, head: str) -> Verdict:
    if not _lines(fixed) - _lines(before):
        if not _lines(before) - _lines(fixed):
            return UNKNOWN, "no-new-text-to-compare"
        if _removal_undone(before, fixed, head):
            return ABSENT, _REMOVED_LINES_RETURNED
        return PRESENT, ""
    introduced = _runs(fixed, 2) - _runs(before, 2)
    if not introduced:
        return UNKNOWN, "no-new-text-to-compare"
    if len(introduced & _runs(head, 2)) > _KEPT_IN_FILE * len(introduced):
        return PRESENT, ""
    return ABSENT, "change-not-at-head"


def _compare(repo_path: str, sha: str, head_sha: str, path: str) -> Verdict:
    parents = _run(repo_path, "rev-list", "--parents", "-n", "1", sha, "--").split()[1:]
    if len(parents) != 1:
        return UNKNOWN, "merge-commit" if parents else "root-commit"
    blobs = [_blob_at(repo_path, revision, path) for revision in (parents[0], sha, head_sha)]
    before_blob, fixed_blob, head_blob = blobs
    if before_blob == fixed_blob:
        return UNKNOWN, "path-not-changed-by-commit"
    if head_blob == fixed_blob:
        return PRESENT, ""
    before, fixed, head = (_text(repo_path, blob) for blob in blobs)
    if "\0" in before + fixed + head:
        return UNKNOWN, "binary-file"
    verdict, detail = _compare_text(before, fixed, head)
    moved = _shares_text
    if head_blob[0] and head_blob == before_blob:
        verdict, detail, moved = ABSENT, "file-back-to-before-fix", _holds_every_line
    elif verdict == ABSENT and not head_blob[0]:
        detail = "thread-path-deleted"
    if (
        verdict == ABSENT
        and detail != _REMOVED_LINES_RETURNED
        and moved(before, fixed, _gained_elsewhere(repo_path, sha, head_sha, path))
    ):
        return PRESENT, "moved-to-another-file"
    return verdict, detail


def check_fix_present(sha: str, head_sha: str, path: str | None, repo_path: str) -> Verdict:
    """Judge a commit that is already an ancestor of the head.

    Returns:
        (verdict, detail). verdict is present, absent, or unknown. detail for
        absent is one of file-back-to-before-fix, change-not-at-head,
        thread-path-deleted, or removed-lines-returned. detail for unknown says
        why no comparison was made: no-thread-path, merge-commit, root-commit,
        path-not-changed-by-commit, binary-file, file-too-large,
        no-new-text-to-compare, or git-error: <git's first stderr line>. An
        unknown is never evidence that the fix is gone.
    """
    if not path:
        return UNKNOWN, "no-thread-path"
    try:
        return _compare(repo_path, sha, head_sha, path)
    except _CannotCompareError as exc:
        return UNKNOWN, str(exc)


# Judge each (sha, path) once, since many threads cite one commit on one path, and
# answer unknown for a new pair after the time budget.
def _within_budget(judge: Callable[[str, str | None], Verdict]) -> Callable[..., Verdict]:
    deadline = time.monotonic() + _BUDGET_SECONDS

    @functools.cache
    def judge_once(sha: str, path: str | None) -> Verdict:
        if time.monotonic() >= deadline:
            return UNKNOWN, "time-budget-spent"
        return judge(sha, path)

    return judge_once


def presence_checker(head_sha: str, repo_path: str) -> Callable[..., Verdict]:
    """Share one time budget and one cache across the comparisons of a run.

    Returns:
        ``check(sha, path)``, which answers as check_fix_present does, or unknown
        with the detail time-budget-spent.
    """
    return _within_budget(lambda sha, path: check_fix_present(sha, head_sha, path, repo_path))


def advisory(thread_id: str, path: str | None, sha: str, detail: str) -> str:
    """Word the stderr line for one absent change.

    Returns:
        One line. The author names the file, so !r keeps control characters out.
    """
    return (
        f"Advisory: thread {thread_id} on {path!r} cites {sha}, but that change is "
        f"not at the head ({detail}). Read the thread again."
    )


# test_pr_merge_ready.py must not reach the optional markdown parser, so the summary
# reads raw comment bodies without HTML comments, where bots hide IDs. An unclosed
# comment hides the rest only from the start of a line. Elsewhere it is plain text.
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_UNCLOSED_COMMENT_RE = re.compile(r"^ {0,3}<!--.*", re.DOTALL | re.MULTILINE)


def _without_html_comments(body: str) -> str:
    # Only text before the last closer can hold a closed comment, so neither
    # pattern rescans the body for each unclosed opener.
    before, closer, after = body.rpartition("-->")
    return _HTML_COMMENT_RE.sub(" ", before + closer) + _UNCLOSED_COMMENT_RE.sub(" ", after)


def _newest_comment_shas(thread: Record) -> list[str]:
    nodes = (thread.get("comments") or {}).get("nodes") or []
    body = str((nodes[-1] or {}).get("body") or "") if nodes else ""
    return find_shas(_without_html_comments(body))


def _judge(sha: str, path: str | None, head_sha: str, repo_path: str) -> Verdict:
    reachable, status, detail = check_ancestor(sha, head_sha, repo_path)
    if reachable:
        return check_fix_present(sha, head_sha, path, repo_path)
    return UNKNOWN, detail or status


def summarize_thread_fixes(threads: list[Record] | None, head_sha: str, repo_path: str) -> Record:
    """Count present, absent, and unknown fixes, and list the absent ones.

    ``threads`` is None when the caller could not read them all.

    Returns:
        ``Checked`` is false when ``threads`` is None. ``Unknown`` counts cited
        commits that could not be compared, and ``UnknownReasons`` counts why, so
        ``ChangeAbsent`` 0 beside a nonzero ``Unknown`` is not a clean result.
    """
    judge = _within_budget(lambda sha, path: _judge(sha, path, head_sha, repo_path))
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
