"""Reopen the issue of a merge that failed its recheck, with the evidence (issue #8520).

This half holds the token that can write. It runs no code of the merge. The rows come from
the half that did, so they are data: GitHub says which issues a merge closed, not the row.
"""

from __future__ import annotations

import json
import re
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.recheck.check import FAIL
from scripts.recheck.merges import named_merges
from scripts.recheck.report import evidence_comment, marker_of
from scripts.recheck.tools import OutsideError, RecheckError, gh, tail

if TYPE_CHECKING:
    from collections.abc import Generator, Iterable, Sequence

    from scripts.recheck.rows import Row

#: Only a comment of this account counts as an earlier report. Anyone can post the marker.
REPORTER = "github-actions[bot]"
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
#: The rows come from the job that ran merged code. These bound what they can reopen.
MAX_REPORTS = 40
MAX_AGE_DAYS = 30
TEXTS = ("id", "condition", "verdict", "evidence")


def read_rows(path: Path) -> list[Row]:
    """Read the rows of a run.

    Returns:
        One row per line that is not empty.

    Raises:
        RecheckError: The file is not there or is not readable.
    """
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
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


@contextmanager
def collected(errors: list[ValueError]) -> Generator[None]:
    """Keep the error of one report, so that the next report still runs."""
    try:
        yield
    except ValueError as exc:
        errors.append(exc)


def raise_joined(errors: Sequence[ValueError], before: str = "") -> None:
    """Raise one error for all of them, an outside error when one of them is."""
    if errors:
        outside = any(isinstance(exc, OutsideError) for exc in errors)
        raise (OutsideError if outside else RecheckError)(before + "; ".join(map(str, errors)))


def report_failure(row: Row, places: list[str]) -> None:
    """Reopen the issues a failed merge closed, once; without one, comment on the merge.

    Args:
        row: The failed row.
        places: Gets each place that a report went to, also when a later one fails.

    Raises:
        RecheckError: The row is not usable, or names another commit than GitHub does,
            or GitHub refused a report. The other issues were tried.
    """
    if not is_usable(row):
        message = f"the row of pull request {tail(repr(row.get('pr')))} is not usable"
        raise RecheckError(message)
    merge = named_merges([row["pr"]])[0]
    if merge.commit != row["merge"]:
        message = f"pull request {merge.pr} merged as {merge.commit}, not as the row says"
        raise RecheckError(message)
    oldest = f"{datetime.now(UTC) - timedelta(days=MAX_AGE_DAYS):%Y-%m-%dT%H:%M:%SZ}"
    if merge.merged_at < oldest:
        message = f"pull request {merge.pr} merged more than {MAX_AGE_DAYS} days ago"
        raise RecheckError(message)
    errors: list[ValueError] = []
    with tempfile.TemporaryDirectory(prefix="recheck-comment-") as folder:
        body = Path(folder) / "comment.md"
        body.write_text(evidence_comment(row), encoding="utf-8")
        for number in merge.issues or (merge.pr,):
            with collected(errors):
                if is_reported(number, marker_of(row)):
                    continue
                # The comment comes last. It marks the report as done, so a rerun of a job
                # that failed before it reports again.
                if merge.issues:
                    gh("issue", "reopen", str(number))
                gh("issue", "comment", str(number), "--body-file", str(body))
                places.append(f"#{number}")
    raise_joined(errors)


def report_rows(rows: Iterable[Row]) -> list[str]:
    """Report each failed merge of a run.

    Returns:
        Where the reports went.

    Raises:
        RecheckError: There are too many failed rows, or a report did not work. The others
            were tried.
    """
    places: list[str] = []
    errors: list[ValueError] = []
    failed = [row for row in rows if row.get("verdict") == FAIL]
    if len(failed) > MAX_REPORTS:
        message = f"{len(failed)} failed rows, more than the {MAX_REPORTS} of one run"
        raise RecheckError(message)
    for row in failed:
        with collected(errors):
            report_failure(row, places)
    raise_joined(errors, f"reported on {', '.join(places) or 'nothing'}; ")
    return places
