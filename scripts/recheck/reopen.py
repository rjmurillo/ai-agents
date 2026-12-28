"""Reopen the issue of a merge that failed its recheck, with the evidence (issue #8520).

This half holds the token that can write. It runs no code of the merge. The rows come from
the half that did, so they are data: GitHub says which issues a merge closed, not the row.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

from scripts.recheck.check import FAIL
from scripts.recheck.merges import named_merges
from scripts.recheck.report import evidence_comment, marker_of
from scripts.recheck.tools import OutsideError, RecheckError, gh

if TYPE_CHECKING:
    from collections.abc import Iterable

#: Only a comment of this account counts as an earlier report. Anyone can post the marker.
REPORTER = "github-actions[bot]"
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
TEXTS = ("id", "condition", "verdict", "evidence")


def read_rows(path: Path) -> list[dict[str, Any]]:
    """Read the rows of a run.

    Raises:
        RecheckError: The file is not there or is not readable.
    """
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    except (OSError, ValueError) as exc:
        message = f"{path} is not readable: {exc}"
        raise RecheckError(message) from exc
    if not all(isinstance(row, dict) for row in rows):
        message = f"{path} holds a line that is not a row"
        raise RecheckError(message)
    return rows


def is_usable(row: dict[str, Any]) -> bool:
    """Say whether a row has the fields that the comment needs, with the right types."""
    checks = row.get("checks")
    return (
        type(row.get("pr")) is int
        and all(COMMIT.match(str(row.get(name))) for name in ("merge", "definitions_from"))
        and isinstance(checks, list)
        and all(
            isinstance(check, dict) and all(isinstance(check.get(name), str) for name in TEXTS)
            for check in checks
        )
    )


def is_reported(number: int, marker: str) -> bool:
    """Say whether this workflow commented on the merge before."""
    path = f"repos/{{owner}}/{{repo}}/issues/{number}/comments?per_page=100"
    pages = json.loads(gh("api", "--paginate", "--slurp", path))
    return any(
        (comment.get("user") or {}).get("login") == REPORTER and marker in (comment["body"] or "")
        for page in pages
        for comment in page
    )


def report_failure(row: dict[str, Any]) -> list[str]:
    """Reopen the issues a failed merge closed, once; without one, comment on the merge.

    Raises:
        RecheckError: The row is not usable, or names another commit than GitHub does.
    """
    if not is_usable(row):
        message = f"the row of pull request {row.get('pr')!r} is not usable"
        raise RecheckError(message)
    merge = named_merges([row["pr"]])[0]
    if merge.commit != row["merge"]:
        message = f"pull request {merge.pr} merged as {merge.commit}, not as the row says"
        raise RecheckError(message)
    done = []
    with tempfile.TemporaryDirectory(prefix="recheck-comment-") as folder:
        body = Path(folder) / "comment.md"
        body.write_text(evidence_comment(row), encoding="utf-8")
        for number in merge.issues or (merge.pr,):
            if is_reported(number, marker_of(row)):
                continue
            # The comment comes last. It marks the report as done, so a rerun of a job that
            # failed before it reports again.
            if merge.issues:
                gh("issue", "reopen", str(number))
            gh("issue", "comment", str(number), "--body-file", str(body))
            done.append(f"#{number}")
    return done


def report_rows(rows: Iterable[dict[str, Any]]) -> list[str]:
    """Report each failed merge of a run and return where the reports went.

    Raises:
        RecheckError: A report did not work. The others were tried first.
    """
    places, errors = [], []
    for row in rows:
        if row.get("verdict") != FAIL:
            continue
        try:
            places += report_failure(row)
        except RecheckError as exc:
            errors.append(exc)
    if errors:
        message = f"reported on {', '.join(places) or 'nothing'}; " + "; ".join(map(str, errors))
        outside = any(isinstance(exc, OutsideError) for exc in errors)
        raise (OutsideError if outside else RecheckError)(message)
    return places
