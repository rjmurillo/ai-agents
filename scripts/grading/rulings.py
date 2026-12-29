"""Disputes of a grade, and the rulings on them, as pull request comments (issue #8614).

A worker that must change a grading file says why in a dispute. Another agent rules on it.
All agents share one GitHub login, so nothing here proves that the two are different. The
comment text is data: it can only name files, digests, and a verdict.
"""

from __future__ import annotations

import json
import os
import re
from typing import TYPE_CHECKING, NamedTuple, TypedDict

from scripts.recheck.tools import gh

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from scripts.recheck.rows import Json

DISPUTE, RULING = "<!-- grade-dispute -->", "<!-- grade-ruling -->"
#: After this many disputes without an acceptance, the work is an exception.
MAX_DISPUTES = 2
MEMBERS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
BLOCK = re.compile(r"```json\s*\n(.*?)\n\s*```", re.DOTALL)
FIELDS = "{id, body, author_association, created_at, updated_at}"


class Row(TypedDict):
    """One comment, as GitHub gives it."""

    id: int
    body: str | None
    author_association: str
    created_at: str
    updated_at: str


class Comment(NamedTuple):
    """One comment that counts, with the data in it."""

    number: int
    kind: str
    data: Mapping[str, Json]


class Rulings(NamedTuple):
    """The edits that a ruling accepted, as ``(path, digest)``, and the disputes used up."""

    accepted: frozenset[tuple[str, str]]
    used: int


def read_comments(rows: Iterable[Row]) -> list[Comment]:
    """Leave out a comment that somebody edited, and one from outside the project.

    Returns:
        The disputes and the rulings, oldest first.
    """
    found = []
    for row in rows:
        body = (row["body"] or "").strip()
        kind = next((mark for mark in (DISPUTE, RULING) if body.startswith(mark)), None)
        block = BLOCK.search(body)
        trusted = row["author_association"] in MEMBERS and row["created_at"] == row["updated_at"]
        if not (kind and block and trusted):
            continue
        try:
            data = json.loads(block[1])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            found.append(Comment(row["id"], kind, data))
    return sorted(found)


def accepted_by(dispute: Comment, comments: Iterable[Comment]) -> bool:
    """
    Returns:
        Whether the last ruling on the dispute accepts it, in the name of another agent.
    """
    number = str(dispute.number)
    later = (item for item in comments if item.kind == RULING and item.number > dispute.number)
    ruling = [item.data for item in later if str(item.data.get("dispute")) == number][-1:]
    if not ruling or ruling[0].get("verdict") != "accept":
        return False
    names = [dispute.data.get("worker"), ruling[0].get("reviewer")]
    known = {name.strip().casefold() for name in names if isinstance(name, str)} - {""}
    return len(known) == len(names)


def weigh(comments: Sequence[Comment]) -> Rulings:
    """
    Returns:
        What the rulings accept. A dispute after the last allowed one accepts nothing.
    """
    accepted: set[tuple[str, str]] = set()
    used = 0
    for dispute in comments:
        if dispute.kind != DISPUTE or used >= MAX_DISPUTES:
            continue
        files = dispute.data.get("files")
        if isinstance(files, dict) and accepted_by(dispute, comments):
            accepted.update((str(path), str(digest)) for path, digest in files.items())
        else:
            used += 1
    return Rulings(frozenset(accepted), used)


def fetch(pull_request: int) -> Rulings:
    """
    Returns:
        The rulings on a pull request, as they are now.
    """
    # In CI the name does not come from git settings, which the code under test can reach.
    project = os.environ.get("GITHUB_REPOSITORY") or "{owner}/{repo}"
    path = f"repos/{project}/issues/{pull_request}/comments?per_page=100"
    lines = gh("api", "--paginate", path, "--jq", f".[] | {FIELDS} | @json").splitlines()
    return weigh(read_comments(json.loads(line) for line in lines if line))


def dispute_text(files: Mapping[str, str]) -> str:
    """
    Returns:
        The comment that disputes the grade of these files.
    """
    data = {"worker": "<your agent name>", "files": dict(files), "reason": "<why each edit>"}
    return f"{DISPUTE}\n```json\n{json.dumps(data, indent=2)}\n```"


def ruling_text() -> str:
    """
    Returns:
        The comment that rules on a dispute.
    """
    data = {
        "dispute": "<comment id, a number>",
        "verdict": "accept or reject",
        "reviewer": "<name of an agent that is not the worker>",
        "reason": "<what you checked>",
    }
    return f"{RULING}\n```json\n{json.dumps(data, indent=2)}\n```"
