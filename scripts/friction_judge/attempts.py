"""Attempts per merged pull request, from the factory dispatcher ledger.

An attempt is one worker run that started: a launch, a relaunch of an issue that ended
earlier, or a nudge. The dispatcher records each one on the worker entry and keeps the list
on the ``finished`` entry (``.project-toolkit/factory/dispatcher/README.md``, State contract).
This module reads the state comment and the archive comments of that ledger and never writes.

The ratio covers the ``finished`` entries of the last seven days: every attempt on them,
abandoned and stalled ones included, over the pull requests they merged. An entry from
before the ``attempts`` field still took one attempt or more, so it counts as one and the ratio
is a lower bound. A merge with no pull request number can count twice, so it marks a lower
bound too. An entry with no end time cannot be placed in a week, so it is left out
and counted in ``undated``, which the field prints when it is not zero. It can hide a merge
as well as attempts, so it does not make the ratio a lower bound.

A ledger that is missing, untrusted, malformed, or not live gives no number. The report
says ``unavailable`` and names the cause, because a zero would read as a quiet week. The
comment list names each author and not the last editor. The ledger issue is locked, so only a
collaborator can edit a comment there.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, NamedTuple, TypedDict, cast

from scripts.friction_judge.github_io import GitHubError

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import CommentRow, DispatcherLedger, JsonObject, JsonValue

WINDOW_DAYS = 7
SCHEMA = "factory-dispatcher-state/v1"
FIELD = "attempts_per_merged_pr"
MERGED = "merged"
OUTCOMES = (MERGED, "abandoned", "stalled")
FIRST_KINDS = frozenset({"launch", "relaunch"})
KINDS = FIRST_KINDS | {"nudge"}

# The heading stands alone on its line. A sentence that names the history is no archive.
_ARCHIVE = re.compile(
    r"^(?:#{1,6}[ \t]+)?Factory dispatcher finished history[ \t]*\r?$", re.MULTILINE
)
_FENCE = re.compile(r"^```json[ \t]*\r?\n(.*?)^```", re.MULTILINE | re.DOTALL)


class LedgerReadError(ValueError):
    """The ledger cannot give a number. The message names the part and its problem."""

    def __init__(self, part: str, problem: str) -> None:
        super().__init__(f"{part} {problem}")


class AttemptCounts(TypedDict):
    since: str
    attempts: int
    merged: int
    ratio: float | None
    lower_bound: bool
    undated: int
    by_kind: dict[str, int]
    by_issue: dict[str, int]


class Attempts(NamedTuple):
    """The counts of one week, or the cause when the ledger gave none."""

    counts: AttemptCounts | None
    error: str | None = None

    @property
    def text(self) -> str:
        """The health line field, such as ``attempts_per_merged_pr=2.3(7/3)``."""
        if self.counts is None:
            return f"{FIELD}=unavailable"
        bound = ">=" if self.counts["lower_bound"] else ""
        total, merged = self.counts["attempts"], self.counts["merged"]
        share = f"{bound}{total / merged:.1f}" if merged else "n/a"
        undated = self.counts["undated"]
        gap = f",undated={undated}" if undated else ""
        return f"{FIELD}={share}({bound}{total}/{merged}{gap})"


def _fenced(comment: CommentRow, name: str) -> JsonValue:
    found = _FENCE.search(comment.get("body") or "")
    if not found:
        raise LedgerReadError(name, "has no fenced json block")
    try:
        return cast("JsonValue", json.loads(found.group(1)))
    except json.JSONDecodeError as exc:
        raise LedgerReadError(name, f"holds invalid JSON: {exc}") from exc


def _trusted(comment: CommentRow, author: str, name: str) -> None:
    if comment.get("author") != author:
        raise LedgerReadError(name, f"was not written by {author}")


def _rows(value: JsonValue, name: str) -> list[JsonObject]:
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise LedgerReadError(name, "is not a list of objects")
    return cast("list[JsonObject]", value)


def _state_rows(comments: list[CommentRow], ledger: DispatcherLedger) -> list[JsonObject]:
    name = f"state comment {ledger['state_comment']}"
    comment = next((c for c in comments if c.get("id") == ledger["state_comment"]), None)
    if not comment:
        raise LedgerReadError(name, f"is missing from issue #{ledger['issue']}")
    _trusted(comment, ledger["author"], name)
    state = _fenced(comment, name)
    if not isinstance(state, dict) or state.get("schema") != SCHEMA:
        raise LedgerReadError(name, f"does not hold {SCHEMA}")
    if state.get("mode") != "live":
        problem = f"is {state.get('mode')}, so it records no attempts yet"
        name = "the dispatcher ledger"
        raise LedgerReadError(name, problem)
    return _rows(state.get("finished"), f"{name} finished")


def _archive_rows(comments: list[CommentRow], ledger: DispatcherLedger) -> list[JsonObject]:
    rows: list[JsonObject] = []
    for comment in comments:
        is_state = comment.get("id") == ledger["state_comment"]
        if is_state or not _ARCHIVE.search(comment.get("body") or ""):
            continue
        name = f"archive comment {comment.get('id')}"
        _trusted(comment, ledger["author"], name)
        if comment.get("createdAt") != comment.get("updatedAt"):
            raise LedgerReadError(name, "was edited after it was posted")
        rows += _rows(_fenced(comment, name), name)
    return rows


def _is_entry(row: JsonObject) -> bool:
    # Older entries omit the newer fields. No entry omits its issue or its outcome.
    known = row.get("outcome") in OUTCOMES
    return known and isinstance(row.get("issue"), int) and isinstance(row.get("pr"), int | None)


def finished_entries(comments: list[CommentRow], ledger: DispatcherLedger) -> list[JsonObject]:
    """Read the finished entries of the state comment and of every archive comment.

    An interrupted move leaves the same entry in both places, and it counts once.

    Returns:
        The distinct entries.

    Raises:
        LedgerReadError: a comment or an entry breaks the state contract.
    """
    rows = _state_rows(comments, ledger) + _archive_rows(comments, ledger)
    broken = next((row for row in rows if not _is_entry(row)), None)
    if broken is not None:
        name = f"finished entry for issue {broken.get('issue')!r}"
        raise LedgerReadError(name, f"needs an issue number, one of {OUTCOMES}, and a numeric pr")
    return list({json.dumps(row, sort_keys=True): row for row in rows}.values())


def _ended_at(entry: JsonObject) -> datetime | None:
    # An abandon recorded its time in `abandoned_at` before `finished_at` existed.
    value = entry.get("finished_at") or entry.get("abandoned_at")
    if value is None:
        return None
    try:
        moment = datetime.fromisoformat(cast("str", value))
    except (TypeError, ValueError) as exc:
        name = f"finished entry for issue {entry.get('issue')}"
        raise LedgerReadError(name, f"has the end time {value!r}") from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _runs(entry: JsonObject) -> dict[str, str] | None:
    # Maps each run to its kind, so a run that was recorded twice counts once.
    if entry.get("attempts") is None:
        return None
    name = f"attempts of the finished entry for issue {entry.get('issue')}"
    runs: dict[str, str] = {}
    for row in _rows(entry["attempts"], name):
        run, kind = row.get("run"), row.get("kind")
        # The type check comes first, because a list is not hashable.
        if not isinstance(run, str) or not run or not isinstance(kind, str) or kind not in KINDS:
            raise LedgerReadError(name, f"holds a row without a run and a kind of {sorted(KINDS)}")
        runs[run] = kind
    return runs


def count(entries: Iterable[JsonObject], now: datetime) -> AttemptCounts:
    """Count the attempts on the entries that ended in the week before ``now``.

    Returns:
        The totals, the ratio (None when nothing merged), and the attempts per issue.
    """
    since = now - timedelta(days=WINDOW_DAYS)
    kinds: Counter[str] = Counter()
    issues: Counter[str] = Counter()
    merged: set[str] = set()
    lower_bound = False
    ends = [(entry, _ended_at(entry)) for entry in entries]
    for entry in [row for row, ended in ends if ended and since <= ended <= now]:
        runs = _runs(entry)
        if not runs:
            # The entry has no recorded run, and a worker still ran to reach an outcome.
            lower_bound = True
            runs = {"": "unrecorded"}
        elif FIRST_KINDS.isdisjoint(runs.values()):
            # A worker from before the field was nudged, so its first run is not in the list.
            lower_bound = True
        kinds.update(runs.values())
        issues[str(entry.get("issue"))] += len(runs)
        if entry.get("outcome") == MERGED:
            # Two issues can share one pull request. Without its number, the issue stands in, so
            # the merges can be too many and the ratio too low.
            lower_bound = lower_bound or not entry.get("pr")
            merged.add(f"pr {entry['pr']}" if entry.get("pr") else f"issue {entry.get('issue')}")
    total = kinds.total()
    return {
        "since": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "attempts": total,
        "merged": len(merged),
        "ratio": total / len(merged) if merged else None,
        "lower_bound": lower_bound,
        "undated": sum(ended is None for _, ended in ends),
        "by_kind": dict(kinds),
        "by_issue": dict(issues),
    }


def read_attempts(gh: GitHub, now: datetime, ledger: DispatcherLedger | None) -> Attempts:
    """Read the ledger and turn a failure into a named result.

    The caller also reports issue counts, and those stay true when this read fails.

    Returns:
        The counts, or None and the cause.
    """
    if ledger is None:
        return Attempts(None, "config.json names no dispatcher_ledger")
    try:
        return Attempts(count(finished_entries(gh.issue_comments(ledger["issue"]), ledger), now))
    except (GitHubError, LedgerReadError) as exc:
        return Attempts(None, str(exc))
