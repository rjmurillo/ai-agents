"""Reopen the issue of a merge that failed its recheck, with the evidence (issue #8520).

This half holds the token that can write. It runs no code of the merge. The rows come from
the half that did, so they are data. GitHub says which merges the sample holds and which
issues a merge closed, not the row.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.recheck.check import FAIL
from scripts.recheck.merges import closed_by
from scripts.recheck.report import evidence_comment, marker_of
from scripts.recheck.tools import RecheckError, collected, gh, raise_joined, tail

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from scripts.recheck.check import Merge
    from scripts.recheck.rows import Row

#: Only a comment of this account counts as an earlier report. Anyone can post the marker.
REPORTER = "github-actions[bot]"
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
TEXTS = ("id", "condition", "verdict", "evidence")


def last_row(line: bytes, path: Path, *, only: bool) -> list[Row]:
    """
    Returns:
        The row after the last line break, or nothing when the run stopped inside it. A file
        that holds only such a line is not a file of rows, so its error stands.

    Raises:
        ValueError: The file holds only a line that is not JSON.
        RecursionError: The same, for a line that nests too deeply.
    """
    try:
        return [json.loads(line)] if line else []
    except (ValueError, RecursionError):
        if only:
            raise
        print(f"{path}: the last row was cut, so it does not count", file=sys.stderr)
        return []


def read_rows(path: Path) -> list[Row]:
    """Read the rows of a run. A run that stopped can leave half a row at the end.

    Returns:
        One row per line that is not empty, without a last line that was cut.

    Raises:
        RecheckError: The file is not there or is not readable.
    """
    try:
        *lines, last = path.read_bytes().split(b"\n")
        rows = [json.loads(line) for line in lines if line]
        rows += last_row(last, path, only=not rows)
    except (OSError, ValueError, RecursionError) as exc:
        message = f"{path} is not readable: {exc}"
        raise RecheckError(message) from exc
    if not all(isinstance(row, dict) for row in rows):
        message = f"{path} holds a line that is not a row"
        raise RecheckError(message)
    return rows


def has_checks(row: Row) -> bool:
    """
    Returns:
        Whether a row has a list of checks with the texts that a report needs.
    """
    checks = row.get("checks")
    return isinstance(checks, list) and all(
        isinstance(check, dict) and all(isinstance(check.get(name), str) for name in TEXTS)
        for check in checks
    )


def is_usable(row: Row) -> bool:
    """
    Returns:
        Whether a row has the fields that the comment needs, with the right types.
    """
    number = row.get("pr")
    return (
        isinstance(number, int)
        and f"{number}".isdecimal()
        and all(
            isinstance(commit, str) and COMMIT.match(commit)
            for commit in (row.get("merge"), row.get("definitions_from"))
        )
        and has_checks(row)
    )


def is_reported(number: int, marker: str) -> bool:
    """
    Returns:
        Whether this workflow commented on the merge before.
    """
    path = f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100"
    pages = json.loads(gh("api", "--paginate", "--slurp", path))
    return any(
        (comment.get("user") or {}).get("login") == REPORTER
        and (comment["body"] or "").startswith(marker)
        for page in pages
        for comment in page
    )


def sampled(row: Row, sample: Mapping[int, Merge]) -> Merge:
    """Find the merge of a row. The job that wrote the row ran merged code.

    Returns:
        The merge, as GitHub names it.

    Raises:
        RecheckError: The row is not usable, or the sample does not hold its merge.
    """
    if not is_usable(row):
        message = f"the row of pull request {tail(repr(row.get('pr')))} is not usable"
        raise RecheckError(message)
    merge = sample.get(row["pr"])
    if merge is None or merge.commit != row["merge"]:
        message = f"the sample does not hold pull request {row['pr']} as {row['merge']}"
        raise RecheckError(message)
    return merge


def places_for(merge: Merge, errors: list[Exception]) -> list[int]:
    """An issue that a person or another merge closed last stays closed.

    Returns:
        The issues that the merge closed; without one, the pull request.
    """
    issues: list[int] = []
    before = len(errors)
    for number in merge.issues:
        with collected(errors):
            if closed_by(number, merge):
                issues.append(number)
    # A lookup that failed is not a "no", so the merge does not get the comment for it.
    return issues or ([] if len(errors) > before else [merge.pr])


def report_failure(row: Row, merge: Merge, places: list[str]) -> None:
    """Reopen the issues a failed merge closed, once; without one, comment on the merge.

    When GitHub refuses a report, the other issues still get theirs before the error.

    Args:
        row: The failed row.
        merge: The merge that it reports.
        places: Gets each place that a report went to, also when a later one fails.
    """
    errors: list[Exception] = []
    with tempfile.TemporaryDirectory(prefix="recheck-comment-") as folder:
        body = Path(folder) / "comment.md"
        body.write_text(evidence_comment(row), encoding="utf-8")
        for number in places_for(merge, errors):
            with collected(errors):
                if is_reported(number, marker_of(row)):
                    continue
                # The comment comes last. It marks the report as done, so a rerun of a job
                # that failed before it reports again.
                if number != merge.pr:
                    gh("issue", "reopen", str(number))
                gh("issue", "comment", str(number), "--body-file", str(body))
                places.append(f"#{number}")
    raise_joined(errors)


def report_rows(rows: Iterable[Row], merges: Sequence[Merge]) -> list[str]:
    """Report each failed merge of a run. An error on one does not stop the others.

    Args:
        rows: The rows of the run.
        merges: The merges that the run had to check, from GitHub.

    Returns:
        Where the reports went.

    Raises:
        RecheckError: There are more failed rows than merges.
    """
    places: list[str] = []
    errors: list[Exception] = []
    sample = {merge.pr: merge for merge in merges}
    failed = [row for row in rows if row.get("verdict") == FAIL]
    if len(failed) > len(sample):
        message = f"{len(failed)} failed rows for a sample of {len(sample)}"
        raise RecheckError(message)
    for row in failed:
        with collected(errors):
            report_failure(row, sampled(row, sample), places)
    raise_joined(errors, f"reported on {', '.join(places) or 'nothing'}")
    return places
