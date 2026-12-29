"""Hold the words, the limits, and the input checks of the dispatch guard.

``dispatch_guard.py`` says what the program does. This module holds the outcomes that a
runner may report, the outcomes that only the program gives, and the checks that refuse a
state, a fact, or a config that breaks its contract.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any

Row = dict[str, Any]

ROUTES_SCHEMA = "factory-dispatch-routes/v1"
STATE_SCHEMA = "factory-dispatcher-state/v1"
ROUTES = frozenset({"done", "retry", "fresh_worker", "takeover", "exception"})
LIMITS = (
    "worker_attempts_per_issue",
    "same_failure",
    "runs_without_handoff",
    "cycles_without_progress",
    "unreadable_cycles",
    "all_unreadable_cycles",
    "report_hours",
    "closed_exception_days",
)
#: How a runner may say that an attempt ended. Any other word goes to the exception state.
ENDED = ("merged", "abandoned", "stalled")
#: How a runner may say that one run failed.
FAILED = ("failed", "never_started", "provider_failure", "launch_rejected", "launch_unresolved")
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
#: What a row of ``failures`` may hold, because the ledger is public.
FAILURE_FIELDS = ("source", "at", "error_class", "signature", "call", "step", "count", "routes")
_WORD = re.compile(r"[A-Za-z0-9][\w.:/#+-]{0,99}")
_SIGNATURE = re.compile(r"[0-9a-f]{12}")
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


def signature(error: str, *scope: str) -> str:
    """Give two failures the same name when only volatile values differ.

    Returns:
        A short hash of the scope, such as a step, and of the error text without its
        volatile values.
    """
    parts = [" ".join(_VOLATILE.sub("#", part.lower()).split()) for part in (*scope, error)]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]


def _is_plain(value: object) -> bool:
    if isinstance(value, list):
        return all(_is_plain(item) for item in value)
    return isinstance(value, int) or (isinstance(value, str) and bool(_WORD.fullmatch(value)))


def public_failure(row: object) -> Row:
    """Keep the documented one-word fields of a failure, and a hash of everything else."""
    entry = row if isinstance(row, dict) else {"error": row}
    kept = {key: entry[key] for key in FAILURE_FIELDS if key in entry and _is_plain(entry[key])}
    if not _SIGNATURE.fullmatch(str(kept.get("signature", ""))):
        kept.pop("signature", None)
    hidden = [str(entry[key]) for key in entry if key not in kept and entry[key] is not None]
    if hidden:
        kept.setdefault("signature", signature(" ".join(hidden)))
    return kept


def known_word(outcome: object) -> str:
    """Give a known outcome as it is and any other word as a hash, for the public ledger."""
    return str(outcome) if outcome in ENDED + FAILED else signature(str(outcome))


def read_moment(value: object, name: str) -> datetime:
    if not isinstance(value, str):
        raise InputError(f"{name} needs a UTC time, not {value!r}")
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InputError(f"{name} needs a UTC time, not {value!r}") from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def read_rows(owner: Row, key: str) -> list[Row]:
    value = owner.get(key)
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise InputError(f"{key} is not a list of objects")
    return value


def read_issue(row: Row, name: str) -> int:
    value = row.get("issue")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise InputError(f"{name} needs a positive number in 'issue', not {value!r}")
    return value


def read_text(row: Row, key: str, name: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{name} needs text in {key!r}")
    return value


def read_section(owner: Row, key: str) -> Row:
    value = owner.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InputError(f"{key} is not an object")
    return value


def check_exceptions(rows: list[Row]) -> None:
    for row in rows:
        lost = EXCEPTION_FIELDS - set(row)
        if lost or not isinstance(row["seen"], dict) or "cycle" not in row["seen"]:
            raise InputError(f"exception {row.get('id')!r} is not complete: {sorted(lost)}")
    if len({str(row["id"]) for row in rows}) != len(rows):
        raise InputError("two exceptions have the same id")


def check_bounds(bounds: Row) -> None:
    for issue, row in bounds.items():
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("worker_attempts"), int)
            or not isinstance(row.get("failures"), dict)
            or not all(isinstance(f, dict) and "runs" in f for f in row["failures"].values())
        ):
            raise InputError(f"issue_bounds of {issue} is not complete")


def check_routes(config: Row) -> None:
    """Check that the config bounds every loop and routes every outcome.

    Raises:
        InputError: a limit or an outcome has no usable value.
    """
    if config.get("schema") != ROUTES_SCHEMA:
        raise InputError(f"the routes config is not {ROUTES_SCHEMA}")
    limits, outcomes = config.get("limits"), config.get("outcomes")
    if not isinstance(limits, dict) or not isinstance(outcomes, dict):
        raise InputError("the routes config needs 'limits' and 'outcomes'")
    for name in LIMITS:
        value = limits.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise InputError(f"limit {name} needs a whole number above 0, not {value!r}")
    if set(outcomes) != OUTCOMES:
        raise InputError(f"these outcomes differ: {sorted(set(outcomes) ^ OUTCOMES)}")
    for name, row in outcomes.items():
        if not isinstance(row, dict) or row.get("route") not in ROUTES or not row.get("to"):
            raise InputError(f"outcome {name} needs a 'to' and a route from {sorted(ROUTES)}")
