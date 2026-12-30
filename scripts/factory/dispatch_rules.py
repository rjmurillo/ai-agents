"""Hold the words, the limits, and the input checks of the dispatch guard.

``dispatch_guard.py`` says what the program does. This module holds the outcomes that a
runner may report, the outcomes that only the program gives, and the checks that refuse a
state, a fact, or a config that breaks its contract.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any, TypeAlias

Row = dict[str, Any]
Json: TypeAlias = "str | int | float | bool | list[Json] | dict[str, Json] | None"

ROUTES_SCHEMA = "factory-dispatch-routes/v1"
STATE_SCHEMA = "factory-dispatcher-state/v1"
ROUTES = frozenset({"done", "retry", "fresh_worker", "takeover", "exception"})
#: True and false, or 1 and 0. A word such as "false" is neither.
FLAGS = (True, False)
LIMITS = (
    "worker_attempts_per_issue",
    "same_failure",
    "runs_without_handoff",
    "cycles_without_progress",
    "unreadable_cycles",
    "all_unreadable_cycles",
    "report_hours",
    "closed_exception_days",
    "failed_rechecks",
    "pending_recheck_days",
    "merges_per_issue",
)
#: How a runner may say that an attempt ended. Any other word goes to the exception state.
ENDED = ("merged", "abandoned", "stalled")
#: Ends that use one of the attempts of the issue.
SPENT = ("abandoned", "stalled")
#: How a runner may say that one run failed.
FAILED = ("failed", "never_started", "provider_failure", "launch_rejected", "launch_unresolved")
#: Failures of a worker's run. No check on GitHub has the name of their step.
IN_RUN = ("never_started", "provider_failure")
#: Failures with no cause in their text, so any two of them on one step are the same failure.
NO_CAUSE = ("never_started", "launch_rejected", "launch_unresolved")
#: Failures that an outage causes, so an outage removes them from the counts.
OUTAGE = ("never_started", "provider_failure")
#: Outcomes that only this program gives.
DERIVED = (
    "same_failure",
    "unreadable",
    "unreadable_open_pr",
    "no_handoff",
    "attempt_cap",
    "repeat_failure",
    "unguarded_launch",
    "cycle_failed",
    "unknown",
)
OUTCOMES = frozenset(ENDED + FAILED + DERIVED)
DISPOSITIONS = ("relaunch", "rewrite", "close", "blocked_human")
#: Reasons on a closed issue that say nobody does the work, so no step has to pass.
DROPPED = ("not_planned", "duplicate")
#: The kinds of step that can fail. ``routes.json`` names how each one runs again.
RECHECKS = ("check", "launch", "merge_train", "cycle", "work")
#: The classes of error that the public ledger may name.
ERROR_CLASSES = (
    "auth",
    "conflict",
    "invalid_request",
    "not_found",
    "permission",
    "rate_limit",
    "rejected",
    "server_error",
    "timeout",
    "transport",
    "unknown",
)
# Lowercase words and short numbers, such as t3_thread_list. A path or a token does not match.
_NAME = re.compile(r"(?=.{1,40}\Z)[a-z]+[0-9]{0,3}(?:[_-]{1,2}(?:[a-z]+[0-9]{0,3}|[0-9]{1,3}))*")
#: What a row of ``failures`` may hold, and the shape of each value. The ledger is public.
FAILURE_FIELDS = {
    "source": _NAME,
    "at": re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)"),
    "error_class": re.compile("|".join(ERROR_CLASSES)),
    "signature": re.compile(r"[0-9a-f]{12}"),
    "call": _NAME,
    "step": _NAME,
    "count": re.compile(r"\d{1,6}"),
    "routes": _NAME,
}
#: What an ``ended`` event may add to the finished entry, because the ledger is public.
FINISHED_FIELDS = frozenset(
    {"abandoned_at", "attempt_receipt", "evidence", "finished_at", "head", "pointer", "pr", "step"}
)
EXCEPTION_FIELDS = frozenset(
    {
        "id",
        "issue",
        "name",
        "entered_at",
        "exited_at",
        "pointer",
        "step",
        "head",
        "evidence",
        "seen",
        "last_reported_at",
        "cleared",
    }
)

# Values that change on each try: IDs, dates, clock times, durations, try counts, long numbers.
_VOLATILE = re.compile(
    r"""\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b
      | \b\d{4}-\d{2}-\d{2}(?:[t ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:z|[+-]\d{2}:?\d{2})?)?
      | \b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\s*[ap]m)?\b
      | \b(?:attempt|try|retry)\s*\#?\d+(?:\s*(?:/|of)\s*\d+)?
      | \b\d+(?:\.\d+)?\s*(?:ms|milliseconds?|s|secs?|seconds?|m|mins?|minutes?|h|hrs?|hours?)\b
      | \b(?=[0-9a-f]*\d)[0-9a-f]{7,64}\b
      | \b\d{4,}\b""",
    re.VERBOSE,
)


class InputError(ValueError):
    """The state, the facts, or the config breaks its contract. The message names the part."""

    @classmethod
    def unless(cls, held: Json, message: str) -> None:
        """Refuse the input when a condition does not hold."""
        if not held:
            raise cls(message)


def signature(error: str, *scope: str) -> str:
    """Give two failures the same name when only volatile values differ.

    Returns:
        A short hash of the scope, such as a step, and of the error text without its
        volatile values.
    """
    parts = [" ".join(_VOLATILE.sub("#", part.lower()).split()) for part in (*scope, error)]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def _is_public(key: str, value: Json) -> bool:
    values = value if isinstance(value, list) else [value]
    return all(FAILURE_FIELDS[key].fullmatch(str(item)) for item in values)


def public_failure(row: Json) -> Row:
    """Remove from a failure what the public ledger must not hold.

    Returns:
        The documented fields whose values have the documented shape. A hash replaces
        everything else.
    """
    entry = row if isinstance(row, dict) else {"error": row}
    kept: Row = {k: v for k, v in entry.items() if k in FAILURE_FIELDS and _is_public(k, v)}
    hidden = [str(value) for key, value in entry.items() if key not in kept and value is not None]
    if hidden:
        kept.setdefault("signature", signature(" ".join(hidden)))
    return kept


def known_word(outcome: str | None) -> str:
    """Hide a word that no list holds, for the public ledger.

    Returns:
        A known outcome as it is, and a hash of any other word.
    """
    return str(outcome) if outcome in ENDED + FAILED else signature(str(outcome))


def recheck_step(row: Row) -> str | None:
    """Name the step that must pass again.

    Returns:
        The failed step of a stuck train holder, or else the step of the exception.
    """
    step: str | None = row.get("failed_step") or row["step"]
    return step


def recheck_kind(row: Row) -> str:
    """Say how the step of an exception runs again.

    Returns:
        One of ``RECHECKS``. An exception with no step is about the whole attempt.
    """
    step = recheck_step(row)
    if step is None:
        return "launch" if row["name"] == "unguarded_launch" else "work"
    if row.get("in_run") and step not in {"launch", "merge_train"}:
        return "work"
    if str(step).startswith("cycle:"):
        return "cycle"
    return str(step) if step in {"launch", "merge_train"} else "check"


def recheck_of(row: Row) -> Row:
    """Read the recheck of an exception.

    Returns:
        The recheck. A row from before the rechecks has none, and stays closed.
    """
    held: Row = row.get("recheck", {"result": None, "failed": 0})
    return held


def is_pending(row: Row) -> bool:
    return bool(recheck_of(row)["result"] == "pending")


def is_name(value: str) -> bool:
    return bool(_NAME.fullmatch(value))


def is_count(value: Json, least: int) -> bool:
    # JSON true is an int in Python, but only a whole number prints as digits alone.
    return repr(value).isdecimal() and int(repr(value)) >= least


def read_moment(value: str, name: str) -> datetime:
    message = f"{name} needs a UTC time, not {value!r}"
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise InputError(message) from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def read_rows(owner: Row, key: str) -> list[Row]:
    if owner.get(key) is None:
        return []
    rows: list[Row] = owner[key]
    held = isinstance(rows, list) and all(isinstance(row, dict) for row in rows)
    InputError.unless(held, f"{key} is not a list of objects")
    return rows


def read_issue(row: Row, name: str) -> int:
    issue = row.get("issue")
    message = f"{name} needs a positive number in 'issue', not {issue!r}"
    InputError.unless(is_count(issue, 1), message)
    return int(row["issue"])


def read_text(row: Row, key: str, name: str) -> str:
    value = row.get(key)
    InputError.unless(isinstance(value, str) and value.strip(), f"{name} needs text in {key!r}")
    return str(value)


def read_end(event: Row) -> Row:
    """Check what an ``ended`` event adds to the public ledger.

    Returns:
        The event without its null fields.
    """
    extra = sorted(set(event) - FINISHED_FIELDS - {"kind", "issue", "outcome", "thread_id"})
    InputError.unless(not extra, f"event ended has fields that no finished entry holds: {extra}")
    source = {key: value for key, value in event.items() if value is not None}
    source.setdefault("evidence", [])
    for key in ("finished_at", "abandoned_at"):
        if key in source:
            read_moment(source[key], f"ended {key!r}")
    return source


def read_section(owner: Row, key: str) -> Row:
    if owner.get(key) is None:
        return {}
    section: Row = owner[key]
    InputError.unless(isinstance(section, dict), f"{key} is not an object")
    return section


def check_exceptions(rows: list[Row]) -> None:
    for row in rows:
        lost = EXCEPTION_FIELDS - set(row)
        held = not lost and isinstance(row["seen"], dict) and "cycle" in row["seen"]
        InputError.unless(held, f"exception {row.get('id')!r} is not complete: {sorted(lost)}")
        recheck = read_section(row, "recheck")
        held = "recheck" not in row or {"result", "since", "cycle", "failed"} <= set(recheck)
        InputError.unless(held, f"the recheck of exception {row['id']!r} is not complete")
    names = {str(row["id"]) for row in rows}
    InputError.unless(len(names) == len(rows), "two exceptions have the same id")


def check_bounds(bounds: Row) -> None:
    for issue, row in bounds.items():
        held = (
            isinstance(row, dict)
            and isinstance(row.get("worker_attempts"), int)
            and isinstance(row.get("failures"), dict)
            and all(isinstance(f, dict) and "runs" in f for f in row["failures"].values())
        )
        InputError.unless(held, f"issue_bounds of {issue} is not complete")


def check_routes(config: Row) -> None:
    """Check that the config bounds every loop and routes every outcome."""
    held = config.get("schema") == ROUTES_SCHEMA
    InputError.unless(held, f"the routes config is not {ROUTES_SCHEMA}")
    limits, outcomes = read_section(config, "limits"), read_section(config, "outcomes")
    for name in LIMITS:
        value = limits.get(name)
        message = f"limit {name} needs a whole number above 0, not {value!r}"
        InputError.unless(is_count(value, 1), message)
    rechecks = read_section(config, "rechecks")
    held = set(rechecks) == set(RECHECKS) and all(rechecks.values())
    InputError.unless(held, f"the config needs one recheck action for each of {RECHECKS}")
    differ = sorted(set(outcomes) ^ OUTCOMES)
    InputError.unless(not differ, f"these outcomes differ: {differ}")
    for name, row in outcomes.items():
        held = isinstance(row, dict) and row.get("route") in ROUTES and row.get("to")
        message = f"outcome {name} needs a 'to' and a route from {sorted(ROUTES)}"
        InputError.unless(held, message)
