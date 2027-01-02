"""Read the lanes of the worker effort test from a local T3 Code state database.

The first message of a lane holds the line that ``effort_test assign`` printed. T3 keeps
that message unchanged, so the line is the record of the assignment.
"""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from itertools import groupby
from operator import itemgetter
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.router_capture import is_factory_link, route

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from scripts.factory.router_types import SourceLink

#: Why a worker lane has no arm. The report prints these names, so a brief can add no other one.
HARDER, QUOTA, STOPPED = "harder", "quota", "stopped"
REASON = f"(?:{HARDER}|{QUOTA}|{STOPPED})"
#: Each test line in a brief starts with this. ``NO_RECORD`` stands for a failed assignment.
PREFIX = "Worker effort test:"
NO_RECORD = f"{PREFIX} none"
#: The last line of a brief whose thread only launches the worker, for a launcher without a shell.
HANDOFF = f"{PREFIX} handoff"
MARK = re.compile(
    rf"{PREFIX} id=(?P<id>\S+) "
    rf"(?:arm=(?P<arm>\S+)|excluded=(?P<excluded>{REASON}(?:,{REASON})*)) key=(?P<key>\S+)"
)

THREADS = """
SELECT t.thread_id, t.created_at,
       json_extract(t.payload_json, '$.title') AS title,
       json_extract(t.payload_json, '$.linkOrigin.label') AS launcher,
       json_extract(t.payload_json, '$.pullRequests') AS links,
       json_extract(t.payload_json, '$.createdBy') = 'agent'
         AND json_extract(t.payload_json, '$.creationSource') = 'mcp' AS launched,
       (SELECT json_extract(m.payload_json, '$.text')
        FROM orchestration_v2_projection_messages m
        WHERE m.thread_id = t.thread_id AND m.role = 'user'
        ORDER BY m.created_at, m.message_id LIMIT 1) AS brief
FROM orchestration_v2_projection_threads t
WHERE t.project_id = :project
ORDER BY t.created_at, t.thread_id
"""

RUNS = """
SELECT r.thread_id, json_extract(r.payload_json, '$.modelSelection') AS selection
FROM orchestration_v2_projection_runs r
JOIN orchestration_v2_projection_threads t USING (thread_id)
WHERE t.project_id = :project
ORDER BY r.thread_id, r.ordinal
"""

SESSIONS = """
SELECT DISTINCT r.thread_id, json_extract(a.payload_json, '$.nativeThreadId') AS session
FROM orchestration_v2_projection_run_attempts a
JOIN orchestration_v2_projection_runs r USING (run_id)
JOIN orchestration_v2_projection_threads t ON t.thread_id = r.thread_id
WHERE t.project_id = :project AND session IS NOT NULL
ORDER BY r.thread_id, session
"""


class Mark(NamedTuple):
    """The assignment line of one lane."""

    test: str
    arm: str | None
    excluded: str | None
    key: str


class Lane(NamedTuple):
    """One thread that an agent launched, with what the report needs from it."""

    created_at: str
    mark: Mark | None
    routes: tuple[tuple[str | None, str | None], ...]
    sessions: tuple[str, ...]
    states: tuple[str, ...]
    prs: frozenset[int]
    failed: bool = False
    misplaced: bool = False
    handoff: bool = False
    thread: str = ""
    title: str | None = None
    launcher: str | None = None


def _last_line(brief: str | None) -> str:
    return (brief or "").rstrip().rpartition("\n")[2]


def find_mark(brief: str | None) -> Mark | None:
    """Read the assignment line at the end of a launch brief.

    A brief can quote an issue, and other people write issues. So a line in the middle of the
    brief does not count.

    Returns:
        The line in parts, or None when the brief does not end with one.
    """
    found = MARK.fullmatch(_last_line(brief))
    return Mark(found["id"], found["arm"], found["excluded"], found["key"]) if found else None


class _Claim(NamedTuple):
    """One thread's link to one PR. The smallest claim on a PR gets the credit."""

    linked_only: bool
    linked_at: datetime
    thread: str
    state: str
    ended: datetime | None


def _claims(row: sqlite3.Row) -> dict[int, _Claim]:
    claims = {}
    for link in cast("list[SourceLink]", json.loads(row["links"] or "[]")):
        source = link.get("source")
        if not is_factory_link(link) or source not in {"agent", "created"}:
            continue
        snapshot = link.get("snapshot") or {}
        closed = snapshot.get("mergedAt") or snapshot.get("closedAt")
        # GitHub leaves out the fraction of a second, so the text does not sort by time.
        ended = datetime.fromisoformat(closed) if closed else None
        if ended and ended < datetime.fromisoformat(row["created_at"]):
            continue
        state = "merged" if snapshot.get("mergedAt") else "closed" if closed else "open"
        claims[link["number"]] = _Claim(
            source != "created",
            datetime.fromisoformat(link.get("linkedAt") or row["created_at"]),
            row["thread_id"],
            state,
            ended,
        )
    return claims


def credit(claims: dict[str, dict[int, _Claim]], takeovers: set[str]) -> dict[str, list[str]]:
    """Give each PR to one thread: the one that made it, else the first that linked it.

    Two lanes can share a PR. With one owner per PR, a shared PR does not join an arm to
    the other one. A PR that ended before the lane started is not work of the lane. A PR
    that merged after a harder lane took it over is ``rescued``, not ``merged``: the lane
    that made it did not finish it.

    Returns:
        The PR states per thread.
    """
    # The last claim on a number stays, so the smallest one goes last.
    best = dict(sorted((pair for found in claims.values() for pair in found.items()), reverse=True))
    # A link that came after the merge is a mention of the PR, not a takeover.
    taken = {
        number
        for thread in takeovers
        for number, claim in claims[thread].items()
        if claim.ended and claim.linked_at < claim.ended
    }
    states: dict[str, list[str]] = {}
    for number, claim in sorted(best.items()):
        rescued = claim.state == "merged" and number in taken and claim.thread not in takeovers
        states.setdefault(claim.thread, []).append("rescued" if rescued else claim.state)
    return states


def read_lanes(database: Path, project: str) -> list[Lane]:
    """Read every lane that an agent launched in the project, in one read-only snapshot.

    Returns:
        The lanes, oldest first.

    Raises:
        ValueError: When the project has no thread. A wrong project ID would else look like a
            test without a result, and the stop rule would never apply.
    """
    args = {"project": project}
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as source:
        source.row_factory = sqlite3.Row
        source.execute("BEGIN")
        threads = list(source.execute(THREADS, args))
        routes = {
            thread: tuple(route(row["selection"]) for row in rows)
            for thread, rows in groupby(source.execute(RUNS, args), itemgetter("thread_id"))
        }
        sessions = {
            thread: tuple(row["session"] for row in rows)
            for thread, rows in groupby(source.execute(SESSIONS, args), itemgetter("thread_id"))
        }
    if not threads:
        message = f"the database has no thread of the project {project!r}"
        raise ValueError(message)
    marks = {row["thread_id"]: find_mark(row["brief"]) for row in threads}
    claims = {row["thread_id"]: _claims(row) for row in threads}
    takeovers = {
        thread for thread, mark in marks.items() if mark and HARDER in (mark.excluded or "")
    }
    states = credit(claims, takeovers)
    return [
        Lane(
            row["created_at"],
            marks[row["thread_id"]],
            routes.get(row["thread_id"], ()),
            sessions.get(row["thread_id"], ()),
            tuple(states.get(row["thread_id"], ())),
            frozenset(claims[row["thread_id"]]),
            _last_line(row["brief"]) == NO_RECORD,
            marks[row["thread_id"]] is None and f"{PREFIX} id=" in (row["brief"] or ""),
            _last_line(row["brief"]) == HANDOFF,
            row["thread_id"],
            row["title"],
            row["launcher"],
        )
        for row in threads
        if row["launched"]
    ]


def private_list(lanes: Iterable[Lane]) -> str:
    """List lanes, one JSON object per line, in the given order.

    Other people write titles. JSON escapes the control characters in them.

    Returns:
        The list. It holds thread IDs and titles, so it is private.
    """
    keys = ("created_at", "launcher", "thread", "title")
    return "\n".join(json.dumps({key: getattr(lane, key) for key in keys}) for lane in lanes)
