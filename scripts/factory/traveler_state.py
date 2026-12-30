"""Read the events of a traveler record from a dispatcher state record. No I/O.

``traveler_events.py`` holds the event model and the rules that keep an event public.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple, cast

from scripts.factory.loop_core import LoopError
from scripts.factory.traveler_events import (
    FROM_SHA,
    POINTER,
    REPO_URL,
    SHA,
    WORD,
    differences,
    make_event,
    matches,
    outcome_key,
    public_id,
    utc_time,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from scripts.factory.loop_core import Json, JsonObject


# The runner can keep an old entry with an unknown time, so this is no failure of the sync.
NO_FINISH_TIME = "finished entries with no valid finish time are left out"


class Projection(NamedTuple):
    """The events that a state record supports, by issue, and what it could not say."""

    events: dict[int, list[JsonObject]]
    warnings: list[str]
    skipped_old: int = 0


def _rows(value: Json) -> list[JsonObject]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def _entry_events(entry: JsonObject, now: str) -> Iterator[tuple[str, JsonObject]]:
    # Gives the kind and the raw fields of each event that a worker or finished entry holds.
    thread, pr, outcome = entry.get("thread_id"), entry.get("pr"), entry.get("outcome")
    runs = _rows(entry.get("attempts"))
    first: JsonObject = {"lane": "worker", "now": now}
    # Each run keeps the lane that it started on. The last run did what came after it.
    base = {**first, "lane": (runs[-1].get("lane") if runs else None) or "worker"}
    if thread is not None:
        fields = {"at": entry.get("launched_at"), "config_version": entry.get("config_version")}
        yield "dispatch", {**first, "key": public_id(thread), "pointer": thread, **fields}
    for row in runs:
        run = row.get("run")
        fields = {"pointer": run, "at": row.get("at"), "detail": row.get("kind")}
        fields |= {"lane": row.get("lane") or "worker", "thread": public_id(thread)}
        yield "run_start", {**first, "key": public_id(run), **fields}
    page = f"{REPO_URL}/pull/{pr}"
    if pr is not None:
        yield "pr", {**base, "key": pr, "pointer": page}
    for row in _rows(entry.get("verdicts")):
        fields = {name: row.get(name) for name in ("pointer", "head", "result", "at")}
        key = f"{row.get('by')}:{row.get('head')}:{row.get('pointer')}"
        yield "verdict", {**base, **fields, "key": key, "lane": row.get("by")}
    if outcome is None:
        return
    if outcome == "merged" and pr is not None:
        fields = {"pointer": page, "head": entry.get("head"), "at": entry.get("merged_at")}
        yield "merge", {**base, "key": pr, **fields}
    last_run = runs[-1].get("run") if runs else None
    finished = _end_time(entry)
    source = public_id(thread or last_run)
    links = entry.get("evidence")
    links = links if isinstance(links, list) else []
    proof = next((link for link in links if matches(POINTER, link)), None)
    fields = {"pointer": proof or thread, "at": finished, "result": outcome}
    yield "outcome", {**base, "key": outcome_key(source, outcome, finished), **fields}


def _end_time(entry: JsonObject) -> str | None:
    # A merge time is not used: the outcome key holds this value, so a finish time that comes
    # later would record a second outcome.
    names = ("finished_at", "abandoned_at")
    return next(filter(None, (utc_time(entry.get(name)) for name in names)), None)


def first_time(state: JsonObject, now: str) -> str:
    """Find where a new record starts.

    Returns:
        The first run of the oldest worker that still runs, or the start of this cycle,
        because the cycle can finish work before its first sync.
    """
    cycle = state.get("last_cycle")
    started = utc_time(cycle.get("started_at")) if isinstance(cycle, dict) else None
    times = [now, *([started] if started else [])]
    for worker in _rows(state.get("active_workers")):
        starts = [
            worker.get("launched_at"),
            *(run.get("at") for run in _rows(worker.get("attempts"))),
        ]
        times.extend(filter(None, map(utc_time, starts)))
    return min(times)


def _run_link(value: Json) -> Json:
    # The guard names a check by its run ID, and GitHub has a page for that ID.
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        return f"{REPO_URL}/runs/{value}"
    return value


def _exception_events(row: JsonObject, now: str) -> Iterator[tuple[str, JsonObject]]:
    base = {"key": row.get("id"), "lane": "orchestrator", "now": now, "detail": row.get("name")}
    base["pointer"] = _run_link(row.get("pointer"))
    yield "exception_enter", {**base, "at": row.get("entered_at")}
    if (again := row.get("reopened_at")) is not None:
        # The same row opened again, and the guard removed its exit time. The row still points
        # at the old failure, and only its evidence can name the new one.
        proof = row.get("evidence")
        links = map(_run_link, reversed(proof if isinstance(proof, list) else [proof]))
        base["pointer"] = next((link for link in links if matches(POINTER, link)), None)
        base["key"] = f"{row.get('id')}:{utc_time(again)}"
        yield "exception_enter", {**base, "at": again}
    if row.get("exited_at") is not None:
        yield "exception_exit", {**base, "at": row["exited_at"]}


def _state_events(state: JsonObject, now: str) -> Iterator[tuple[Json, str, JsonObject]]:
    # Gives the issue, the kind and the raw fields of each event in a state record.
    # `pending_launch` is absent on purpose: a reservation is not a dispatch, and it holds
    # launch arguments that must not reach a public comment.
    for section in ("finished", "active_workers"):
        for entry in _rows(state.get(section)):
            for kind, fields in _entry_events(entry, now):
                yield entry.get("issue"), kind, fields
    for row in _rows(state.get("exceptions")):
        if row.get("issue") is not None:
            for kind, fields in _exception_events(row, now):
                yield row["issue"], kind, fields
    for row in _rows(state.get("config_changes")):
        # June's local job numbers its cycles. The T3 runner names a cycle by its run ID.
        cycle = str(row.get("cycle"))
        key = cycle if cycle.isdecimal() else public_id(cycle)
        fields = {"key": key, "lane": "orchestrator", "now": now}
        fields |= {"pointer": row.get("to"), "config_version": row.get("to"), "at": row.get("at")}
        issues = row.get("issues")
        for issue in issues if isinstance(issues, list) else []:
            yield issue, "config_change", {**fields, "detail": f"from {row.get('from')}"}


def _safe_event(kind: str, fields: JsonObject) -> tuple[JsonObject, list[str]]:
    """Build an event, and leave out each optional value that is not public.

    Returns:
        The event, and the names of the values it lost.
    """
    checks = {"pointer": POINTER, "head": SHA, "result": WORD, "detail": WORD}
    checks["config_version"] = checks["head"]
    fields = dict(fields)
    if kind == "config_change":
        checks["detail"] = FROM_SHA
    lost = [
        name
        for name, pattern in checks.items()
        if fields.get(name) is not None and not matches(pattern, fields[name])
    ]
    if fields.get("at") is not None and utc_time(fields["at"]) is None:
        lost.append("at")
    fields.update(dict.fromkeys(lost))
    key, lane, now = (fields.pop(name) for name in ("key", "lane", "now"))
    return make_event(kind, key, lane, cast("str", now), **fields), lost


def _current(state: JsonObject, since: str) -> tuple[JsonObject, int, list[str]]:
    """Leave out what ended before ``since``, and each finished entry with no end time.

    Returns:
        The state to project, the number of old finished entries, and the warnings.
    """
    finished = _rows(state.get("finished"))
    timed = [(entry, _end_time(entry)) for entry in finished]
    kept = [entry for entry, end in timed if end is not None and end >= since]
    unknown = sorted({str(entry.get("issue")) for entry, end in timed if end is None})
    issues = ", ".join(number if number.isdecimal() else "?" for number in unknown)
    warnings = [f"{NO_FINISH_TIME}: {issues}"] if unknown else []
    old = sum(end is not None and end < since for _, end in timed)
    rows = {
        name: [
            row for row in _rows(state.get(name)) if (utc_time(row.get(field)) or since) >= since
        ]
        for name, field in (("exceptions", "exited_at"), ("config_changes", "at"))
    }
    return cast("JsonObject", {**state, "finished": kept, **rows}), old, warnings


def project(state: JsonObject, now: str, since: str = "") -> Projection:
    """List the events that a dispatcher state record supports.

    Args:
        state: The state record.
        now: The time of the record.
        since: Where the record starts. Work that ended earlier is skipped.

    Returns:
        The events by issue number, one warning per value or event left out, and the number
        of old finished entries.
    """
    state, old, warnings = _current(state, since)
    found: dict[int, dict[str, JsonObject]] = {}
    for issue, kind, fields in _state_events(state, now):
        # A bool is also an int in Python, and its text is no number.
        if not isinstance(issue, int) or not str(issue).isdecimal() or not issue:
            warnings.append(f"{kind}: the row names no issue number")
            continue
        try:
            event, lost = _safe_event(kind, fields)
        except LoopError as exc:
            warnings.append(f"issue {issue}: {exc.message}; the event is left out")
            continue
        warnings.extend(
            f"issue {issue}: {kind}: {name} is not public or not valid" for name in lost
        )
        name, rows = cast("str", event["id"]), found.setdefault(issue, {})
        first = rows.setdefault(name, event)
        # A repeated row can hold a value that the first one left out.
        rows[name] = {**first, **{k: v for k, v in event.items() if first.get(k) is None}}
        if changed := differences(first, event):
            fields_text = ", ".join(changed)
            warnings.append(f"issue {issue}: two {kind} rows differ in {fields_text}; one counts")
    events = {issue: list(rows.values()) for issue, rows in found.items()}
    return Projection(events, warnings, old)
