"""Judge the commits that review comments cite against a pull request head.

Four steps, in file order: find the SHAs in a comment, check that each is an
ancestor of the head (``check_ancestor``), check that the change it made still
stands there (``check_fix_present``), and summarize that for resolved threads
(``summarize_thread_fixes``). Shared by check_review_thread_resolution_shas.py
and test_pr_merge_ready.py. Stdlib only, so it runs under bare python3, and it
reads the local clone only.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Iterator
from typing import Any

_GIT_TIMEOUT_SECONDS = 30
_HEX_SHA = re.compile(r"[0-9a-fA-F]{4,40}")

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


def find_shas(text: str) -> list[str]:
    """Return each SHA that ``text`` names, lowercased, once, in order."""
    # A link and its definition name the same commit; check each SHA once.
    run_ids = {match.start(1) for match in _RUN_ID_RE.finditer(text)}
    shas = dict.fromkeys(
        match.group(1).lower()
        for match in _SHA_RE.finditer(text)
        if not _is_run_id(match, run_ids) and not _is_path_fragment(text, match)
    )
    return list(shas)


def _git(repo_path: str, *args: str) -> tuple[int, str, str]:
    """Run git; a timeout or a git that cannot start returns rc -1 and the reason."""
    try:
        result = subprocess.run(
            ["git", "-C", repo_path, *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return -1, "", f"git {args[0]} timed out after {_GIT_TIMEOUT_SECONDS}s"
    except OSError as exc:
        return -1, "", f"git could not run: {exc}"
    return result.returncode, result.stdout, result.stderr


def _git_error(stderr: str) -> str:
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return f"git-error: {lines[0]}" if lines else "git-error"


def _classify_unresolved(sha: str, repo_path: str) -> tuple[bool, str, str]:
    returncode, stdout, stderr = _git(repo_path, "rev-parse", f"--disambiguate={sha}")
    if returncode != 0:
        return False, "invalid", _git_error(stderr)
    candidates = [line for line in stdout.splitlines() if line.strip()]
    if len(candidates) > 1:
        return False, "ambiguous", f"{len(candidates)} objects share this prefix"
    if candidates:
        return False, "invalid", "not-a-commit"
    return False, "invalid", "missing-object"


def _shadowing_ref(sha: str, repo_path: str) -> tuple[bool, str]:
    """Return (shadowed, git stderr): whether a ref is named like ``sha``.

    ``git rev-parse`` tries a ref of that name before an object-name prefix, so
    a branch or tag called ``abc1234`` makes a cited ``abc1234`` resolve to the
    ref's tip instead of the commit the reviewer meant. The names tried are the
    ``gitrevisions`` dwim list after ``$GIT_DIR/<name>``, which a lowercase
    ``sha`` cannot match (``check_ancestor`` lowercases).

    On a case-insensitive filesystem (macOS APFS and Windows NTFS defaults) a
    loose ref such as ``refs/heads/ABC1234`` also wins for ``abc1234``, yet
    ``for-each-ref`` lists it with its stored case. So every ref is listed once
    and compared casefolded against the exact names; ``for-each-ref`` also
    lists refs below a match, which the exact-name compare ignores. On a
    case-sensitive filesystem this flags ``refs/heads/ABC1234`` although git
    would not resolve it, which fails closed on a rare name.
    """
    exact = {
        name.casefold()
        for name in (
            f"refs/{sha}",
            f"refs/tags/{sha}",
            f"refs/heads/{sha}",
            f"refs/remotes/{sha}",
            f"refs/remotes/{sha}/HEAD",
        )
    }
    returncode, stdout, stderr = _git(repo_path, "for-each-ref", "--format=%(refname)")
    if returncode != 0:
        return False, stderr or f"git for-each-ref exited {returncode}"
    return any(line.strip().casefold() in exact for line in stdout.splitlines()), ""


def check_ancestor(sha: str, head_sha: str, repo_path: str) -> tuple[bool, str, str]:
    """Classify a SHA as (reachable, status, detail).

    status is reachable, unreachable, ambiguous, or invalid; the gate fails on
    the last three. detail says why an invalid SHA failed: not-a-sha (not 4 to
    40 hex digits), ref-name-collision (a ref carries the same name; for an
    abbreviated SHA git would resolve the ref, not the commit, and a full
    40-digit SHA is refused the same way), missing-object (not in the local
    clone), not-a-commit, or git-error: <git's first stderr line>.

    The SHA is lowercased before git sees it. Object-name prefixes are case
    insensitive, but git reads an all-uppercase name as a root ref under
    ``$GIT_DIR`` (``$GIT_DIR/ABC1234``) before it tries an object. A lowercase
    name is never a root ref, so the first dwim entry cannot shadow it. The
    remaining ref dwim entries are checked by ``_shadowing_ref``, casefolded.
    """
    if not _HEX_SHA.fullmatch(sha):
        return False, "invalid", "not-a-sha"
    sha = sha.lower()
    # rev-parse --verify --quiet exits 1 when the name does not resolve to a
    # commit; any other nonzero exit is git itself failing.
    returncode, stdout, stderr = _git(
        repo_path, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}"
    )
    if returncode == 1:
        return _classify_unresolved(sha, repo_path)
    if returncode != 0:
        return False, "invalid", _git_error(stderr)

    shadowed, probe_error = _shadowing_ref(sha, repo_path)
    if probe_error:
        return False, "invalid", _git_error(probe_error)
    if shadowed:
        return False, "invalid", "ref-name-collision"

    returncode, _, stderr = _git(repo_path, "merge-base", "--is-ancestor", stdout.strip(), head_sha)
    if returncode == 0:
        return True, "reachable", ""
    if returncode == 1:
        return False, "unreachable", ""
    return False, "invalid", _git_error(stderr)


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
# When the thread's file is back to its exact content from before the commit, only
# another file with most of the change shows a move.
_MOVED_AFTER_EXACT_REVERT = 0.5
# A commit that only removed lines is undone when most of them are back.
_REMOVED_LINES_BACK = 0.5
_REMOVED_LINES_RETURNED = "removed-lines-returned"

_TOKEN_RE = re.compile(r"\w+|[^\w\s]")

Runs = set[tuple[str, ...]]


class _GitFailureError(Exception):
    """git could not answer, so the presence of the change is unknown."""


def _run(repo_path: str, *args: str) -> str:
    returncode, stdout, stderr = _git(repo_path, *args)
    if returncode != 0:
        raise _GitFailureError(_git_error(stderr))
    return stdout


def _blob_at(repo_path: str, revision: str, path: str) -> str:
    """Return the blob id of ``path`` at ``revision``, or "" when it has no such file."""
    listing = _run(
        repo_path, "--literal-pathspecs", "ls-tree", "--full-tree", "-z", revision, "--", path
    )
    for entry in listing.split("\0"):
        meta, _, name = entry.partition("\t")
        fields = meta.split()
        if name == path and len(fields) == 3 and fields[1] == "blob":
            return fields[2]
    return ""


def _text(repo_path: str, blob: str) -> str:
    return _run(repo_path, "cat-file", "blob", blob) if blob else ""


def _runs(text: str, length: int) -> Runs:
    """Return every run of ``length`` adjacent tokens in ``text``."""
    tokens = _TOKEN_RE.findall(text)
    return set(zip(*(tokens[start:] for start in range(length)), strict=False))


def _lines(text: str) -> set[str]:
    return {line.strip() for line in text.splitlines() if line.strip()}


def _added_text_by_file(diff: str) -> Iterator[str]:
    """Yield the added lines of each file in a ``git diff -U0`` output."""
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


def _moved_to_another_file(
    repo_path: str, sha: str, head_sha: str, introduced: Runs, share: float
) -> bool:
    if not introduced:
        return False
    diff = _run(
        repo_path,
        *("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0"),
        *(sha, head_sha, "--"),
    )
    needed = share * len(introduced)
    return any(len(introduced & _runs(text, 3)) >= needed for text in _added_text_by_file(diff))


def _removal_undone(before: str, fixed: str, head: str) -> bool:
    removed = _lines(before) - _lines(fixed)
    return len(removed & _lines(head)) >= _REMOVED_LINES_BACK * len(removed)


def _compare_text(before: str, fixed: str, head: str) -> tuple[str, str]:
    """Judge from the thread's file alone whether the change still stands."""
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
    if fixed_blob == head_blob:
        return PRESENT, ""

    before, fixed, head = (_text(repo_path, blob) for blob in blobs)
    if "\0" in before + fixed + head:
        return UNKNOWN, "binary-file"
    verdict, detail = _compare_text(before, fixed, head)
    share = _MOVED_ELSEWHERE
    if head_blob and head_blob == before_blob:
        verdict, detail, share = ABSENT, "file-back-to-before-fix", _MOVED_AFTER_EXACT_REVERT
    if verdict == ABSENT and detail != _REMOVED_LINES_RETURNED:
        triples = _runs(fixed, 3) - _runs(before, 3)
        if _moved_to_another_file(repo_path, sha, head_sha, triples, share):
            return PRESENT, "moved-to-another-file"
    return verdict, detail


def check_fix_present(sha: str, head_sha: str, path: str | None, repo_path: str) -> tuple[str, str]:
    """Return (verdict, detail) for a commit that is already an ancestor of the head.

    verdict is present, absent, or unknown. detail for absent is one of
    file-back-to-before-fix, change-not-at-head, thread-path-deleted, or
    removed-lines-returned. detail for unknown says why no comparison was made:
    no-thread-path, merge-commit, root-commit, path-not-changed-by-commit,
    binary-file, no-new-text-to-compare, or git-error: <git's first stderr line>.
    An unknown is never evidence that the fix is gone.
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


def _newest_comment_shas(thread: dict[str, Any]) -> list[str]:
    nodes = (thread.get("comments") or {}).get("nodes") or []
    body = str((nodes[-1] or {}).get("body") or "") if nodes else ""
    return find_shas(_HTML_COMMENT_RE.sub(" ", body))


def _judge(sha: str, path: str | None, head_sha: str, repo_path: str) -> tuple[str, str]:
    reachable, status, detail = check_ancestor(sha, head_sha, repo_path)
    if not reachable:
        return UNKNOWN, detail or status
    return check_fix_present(sha, head_sha, path, repo_path)


def summarize_thread_fixes(
    threads: list[dict[str, Any]] | None, head_sha: str, repo_path: str
) -> dict[str, Any]:
    """Count present, absent, and unknown fixes, and list the absent ones.

    ``threads`` is None when the caller could not read them all, which gives
    ``Checked`` false. ``Unknown`` counts cited commits that could not be
    compared, for example because the clone lacks them, so ``ChangeAbsent`` 0
    beside a nonzero ``Unknown`` is not a clean result.
    """
    verdicts: dict[tuple[str, str | None], tuple[str, str]] = {}
    counts = {PRESENT: 0, ABSENT: 0, UNKNOWN: 0}
    absent: list[dict[str, Any]] = []
    for thread in threads or []:
        if not thread.get("isResolved"):
            continue
        path = thread.get("path")
        for sha in _newest_comment_shas(thread):
            key = (sha, path)
            if key not in verdicts:
                verdicts[key] = _judge(sha, path, head_sha, repo_path)
            verdict, detail = verdicts[key]
            counts[verdict] += 1
            if verdict == ABSENT:
                absent.append(
                    {
                        "ThreadId": thread.get("id"),
                        "Path": path,
                        "Sha": sha,
                        "Status": STATUS_CHANGE_ABSENT,
                        "Detail": detail,
                    }
                )
    return {
        "Checked": threads is not None,
        "Present": counts[PRESENT],
        "ChangeAbsent": counts[ABSENT],
        "Unknown": counts[UNKNOWN],
        "References": absent,
    }
