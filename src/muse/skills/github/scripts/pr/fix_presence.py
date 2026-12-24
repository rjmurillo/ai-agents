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
from typing import TYPE_CHECKING, Any

from commit_ancestry import check_ancestor, git_error, run_git

if TYPE_CHECKING:
    from collections.abc import Iterator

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

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")

Runs = set[tuple[str, ...]]


class _GitFailureError(Exception):
    """git could not answer, so the presence of the change is unknown."""

    def __init__(self, stderr: str) -> None:
        super().__init__(git_error(stderr))


def _run(repo_path: str, *args: str) -> str:
    returncode, stdout, stderr = run_git(repo_path, *args)
    if returncode != 0:
        raise _GitFailureError(stderr)
    return stdout


# The blob id of a path at a revision, or "" when it has no such file.
def _blob_at(repo_path: str, revision: str, path: str) -> str:
    listing = _run(
        repo_path, "--literal-pathspecs", "ls-tree", "--full-tree", "-z", revision, "--", path
    )
    for entry in listing.split("\0"):
        meta, _, name = entry.partition("\t")
        if name == path and " blob " in meta:
            return meta.split()[-1]
    return ""


def _text(repo_path: str, blob: str) -> str:
    return _run(repo_path, "cat-file", "blob", blob) if blob else ""


# Every run of ``length`` adjacent tokens in the text.
def _runs(text: str, length: int) -> Runs:
    tokens = _TOKEN_RE.findall(text)
    return set(zip(*(tokens[start:] for start in range(length)), strict=False))


def _lines(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip()}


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


def _gained_elsewhere(repo_path: str, sha: str, head_sha: str) -> Iterator[str]:
    diff = _run(
        repo_path,
        *("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0"),
        *(sha, head_sha, "--"),
    )
    return _added_text_by_file(diff)


# One file gained enough of the fix's new text, also when it was reworded there.
def _shares_text(before: str, fixed: str, gained: Iterator[str]) -> bool:
    triples = _runs(fixed, 3) - _runs(before, 3)
    needed = max(_MOVED_ELSEWHERE * len(triples), _MOVED_AT_LEAST)
    return any(len(triples & _runs(text, 3)) >= needed for text in gained)


# One file gained every line the fix added. After an exact revert only this shows
# a move: a small fix shares short runs with unrelated code.
def _holds_every_line(before: str, fixed: str, gained: Iterator[str]) -> bool:
    added = _lines(fixed) - _lines(before)
    return bool(added) and any(added <= _lines(text) for text in gained)


def _removal_undone(before: str, fixed: str, head: str) -> bool:
    removed = _lines(before) - _lines(fixed)
    return len(removed & _lines(head)) >= _REMOVED_LINES_BACK * len(removed)


# Judge from the thread's file alone whether the change still stands.
def _compare_text(before: str, fixed: str, head: str) -> tuple[str, str]:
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
    return ABSENT, "change-not-at-head" if head else "thread-path-deleted"


def _compare(repo_path: str, sha: str, head_sha: str, path: str) -> tuple[str, str]:
    parents = _run(repo_path, "rev-list", "--parents", "-n", "1", sha, "--").split()[1:]
    if len(parents) != 1:
        return UNKNOWN, "merge-commit" if parents else "root-commit"
    blobs = [_blob_at(repo_path, revision, path) for revision in (parents[0], sha, head_sha)]
    before_blob, fixed_blob, head_blob = blobs
    if before_blob == fixed_blob:
        return UNKNOWN, "path-not-changed-by-commit"
    before, fixed, head = (_text(repo_path, blob) for blob in blobs)
    if head_blob == fixed_blob:
        verdict, detail = PRESENT, ""
    elif "\0" in before + fixed + head:
        verdict, detail = UNKNOWN, "binary-file"
    else:
        verdict, detail = _compare_text(before, fixed, head)
        moved = _shares_text
        if head_blob and head_blob == before_blob:
            verdict, detail, moved = ABSENT, "file-back-to-before-fix", _holds_every_line
        if (
            verdict == ABSENT
            and detail != _REMOVED_LINES_RETURNED
            and moved(before, fixed, _gained_elsewhere(repo_path, sha, head_sha))
        ):
            verdict, detail = PRESENT, "moved-to-another-file"
    return verdict, detail


def check_fix_present(sha: str, head_sha: str, path: str | None, repo_path: str) -> tuple[str, str]:
    """Judge a commit that is already an ancestor of the head.

    Returns:
        (verdict, detail). verdict is present, absent, or unknown. detail for
        absent is one of file-back-to-before-fix, change-not-at-head,
        thread-path-deleted, or removed-lines-returned. detail for unknown says
        why no comparison was made: no-thread-path, merge-commit, root-commit,
        path-not-changed-by-commit, binary-file, no-new-text-to-compare, or
        git-error: <git's first stderr line>. An unknown is never evidence that
        the fix is gone.
    """
    if not path:
        return UNKNOWN, "no-thread-path"
    try:
        return _compare(repo_path, sha, head_sha, path)
    except _GitFailureError as exc:
        return UNKNOWN, str(exc)


# test_pr_merge_ready.py must not reach the optional markdown parser, so the summary
# reads raw comment bodies without HTML comments, where bots hide IDs.
_HTML_COMMENT_RE = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)


def _newest_comment_shas(thread: Record) -> list[str]:
    nodes = (thread.get("comments") or {}).get("nodes") or []
    body = str((nodes[-1] or {}).get("body") or "") if nodes else ""
    return find_shas(_HTML_COMMENT_RE.sub(" ", body))


def _judge(sha: str, path: str | None, head_sha: str, repo_path: str) -> tuple[str, str]:
    reachable, status, detail = check_ancestor(sha, head_sha, repo_path)
    if reachable:
        return check_fix_present(sha, head_sha, path, repo_path)
    return UNKNOWN, detail or status


def summarize_thread_fixes(threads: list[Record] | None, head_sha: str, repo_path: str) -> Record:
    """Count present, absent, and unknown fixes, and list the absent ones.

    ``threads`` is None when the caller could not read them all.

    Returns:
        ``Checked`` is false when ``threads`` is None. ``Unknown`` counts cited
        commits that could not be compared, for example because the clone lacks
        them, so ``ChangeAbsent`` 0 beside a nonzero ``Unknown`` is not a clean
        result.
    """
    judge = functools.cache(_judge)  # Many threads cite one commit on one path.
    judged = [
        (thread, sha, *judge(sha, thread.get("path"), head_sha, repo_path))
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
