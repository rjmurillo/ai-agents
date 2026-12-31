"""Build, check and join the events of a traveler record. This module does no I/O.

A traveler record is the evidence list of one issue: each dispatch, run start, outcome,
verdict, PR, merge, exception entry and exit, and config change. The events live in
append-only comments on the issue. ``traveler-record.md`` in
``.project-toolkit/factory/dispatcher/`` owns the contract. ``traveler_state.py`` reads the
events from a state record, and ``traveler.py`` holds the commands.

The comments are public, so an event is built from named fields only, and each value must
match its pattern. A value that does not match is left out and reported.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING, NamedTuple, cast
from urllib.parse import unquote

from scripts.factory.loop_core import (
    EXIT_LOGIC,
    JsonObject,
    LoopError,
    load_json_strict,
    schema_errors,
)
from scripts.redact_secrets import redact, redact_ci_sink

if TYPE_CHECKING:
    from collections.abc import Iterable

    from scripts.factory.loop_core import Json

REPO = "rjmurillo/ai-agents"
REPO_URL = f"https://github.com/{REPO}"
AUTHOR = "rjmurillo"
MARKER = "<!-- factory-traveler:v1 -->"
# GitHub refuses a comment over 65,536 characters. A test holds the worst case below it.
MAX_EVENTS = 30

KINDS = (
    "config_change",
    "dispatch",
    "run_start",
    "exception_enter",
    "exception_exit",
    "pr",
    "verdict",
    "merge",
    "outcome",
)
_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_THREAD = r"(?:run:)?thread:[A-Za-z0-9_.:%-]{1,390}"
_LAUNCH = r"mcp:launch:[0-9a-f]{64}"
_SHA = r"[0-9a-f]{40}"
_PAGE = (
    r"(?:issues/\d+|commit/[0-9a-f]{7,40}|(?:actions/)?runs/\d+(?:/(?:job|attempts)/\d+)?"
    rf"|pull/\d+(?:/(?:files|checks|commits(?:/{_SHA})?))?)"
    r"(?:#(?:issuecomment-|pullrequestreview-|discussion_r|issue-|event-)\d+)?"
)
# A name holds lowercase letters only, so no credential and no path has its form.
_WORD = r"(?=.{1,40}(?![a-z_-]))[a-z]+(?:[_-][a-z]+)*"
# A word and numbers, such as worker_stalled:7:2026-12-29T18:00:00Z.
_NUMBERED = rf"(?=.)(?:{_WORD}(?![a-z]))?[0-9TZ:.-]{{0,60}}"
_TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
_LINK = rf"(?:{re.escape(REPO_URL)}/{_PAGE}|(?:mcp:)?{_UUID}|{_LAUNCH}|{_THREAD}|{_SHA})"
# The public name of a thread or a run: its ID, or a hash of an ID that must stay private.
_SOURCE = rf"(?:{_LINK}|hidden-[0-9a-f]{{16}})"
_END = r"(?![\s\S])"
SHA = rf"^{_SHA}{_END}"
FROM_SHA = rf"^from {_SHA}{_END}"
POINTER = rf"^{_LINK}{_END}"
WORD = rf"^{_WORD}{_END}"
TIME = rf"^{_TIME}{_END}"
_KEYS = {
    "config_change": rf"(?:\d{{1,9}}|(?P<link>{_SOURCE}))",
    "dispatch": _SOURCE,
    "run_start": _SOURCE,
    "exception_enter": _NUMBERED,
    "exception_exit": _NUMBERED,
    "pr": r"\d{1,9}",
    "merge": r"\d{1,9}",
    "verdict": f"(?P<word>{_WORD}):{_SHA}:(?P<link>{_LINK})",
    "outcome": f"(?:(?P<link>{_SOURCE}):)?(?P<word>{_WORD}):{_TIME}",
}
IDS = {kind: rf"^{kind}:{key}{_END}" for kind, key in _KEYS.items()}
_OWN_PAGE = re.compile(rf"{re.escape(REPO_URL)}/{_PAGE}")
# Outside a page of this repository, a slash, a backslash or a home sign can start a path.
_PATH = re.compile(r"[/\\~]")
# An imported thread ID holds the session ID of its provider. A Claude project folder name
# holds a local path: -var-home-jane-src, or C--Users-jane-src.
_PRIVATE = re.compile(r"\bimport:|(?<![\w-])-\w|(?<![A-Za-z0-9])[A-Za-z]--\w", re.IGNORECASE)
_TOKEN = re.compile(r"(?<![A-Za-z])sk-\w|AIza|glpat-|npm_|hf_|AKIA|gh[opsu]_|github_pat_|xox[a-z]-")
_RUN = re.compile(r"^run_start:run:thread:(.+):ordinal:\d+$")
_BLOCK = re.compile(r"^```json[ \t]*\r?\n(.*?)^```", re.MULTILINE | re.DOTALL)

_TEXT: JsonObject = {"type": "string"}
EVENT_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["id", "kind", "at", "recorded_at", "lane", "pointer"],
    "additionalProperties": False,
    "properties": {
        "id": _TEXT,
        "kind": {"enum": list(KINDS)},
        "at": {"type": ["string", "null"], "pattern": TIME},
        "recorded_at": {**_TEXT, "pattern": TIME},
        "lane": {**_TEXT, "pattern": WORD},
        "pointer": {"type": ["string", "null"], "pattern": POINTER},
        "result": {**_TEXT, "pattern": WORD},
        "head": {**_TEXT, "pattern": f"^{_SHA}{_END}"},
        "config_version": {**_TEXT, "pattern": f"^{_SHA}{_END}"},
        "thread": {**_TEXT, "pattern": rf"^{_SOURCE}{_END}"},
        "detail": {**_TEXT, "pattern": rf"^(?:from {_SHA}|{_WORD}){_END}"},
    },
}


class Record(NamedTuple):
    """The joined events of one issue."""

    events: list[JsonObject]
    conflicts: list[JsonObject]
    rejected: list[JsonObject]
    last_recorded_at: str | None


def _plain(text: str) -> str:
    # Percent encoding can hide a path, and it can have more than one layer.
    while (plain := unquote(text)) != text:
        text = plain
    return text


def matches(pattern: str, value: Json) -> bool:
    """Check that ``value`` has the shape of ``pattern`` and holds no secret or local path.

    Returns:
        True when the value can be public.
    """
    if not isinstance(value, str) or not re.search(pattern, value):
        return False
    plain = _plain(value)
    if any(rule.search(plain) for rule in (_PRIVATE, _TOKEN)):
        return False
    if _PATH.search(_OWN_PAGE.sub("", plain)):
        return False
    # T3 ends a run ID with `:ordinal:1`, and `fix-token:ordinal` is no assignment.
    value, plain = (re.sub(r":ordinal:\d+$", "", text) for text in (value, plain))
    # The first check finds a token by its form, and the second one finds `password:value`.
    return all(
        redact(text, include_hex=False).text == text and redact_ci_sink(text).text == text
        for text in (value, plain)
    )


def bad_fields(event: JsonObject) -> list[str]:
    """Find each field that breaks the schema or is not public. Writer and reader share this.

    Returns:
        The sorted field names.
    """
    names = {line.split(":", 1)[0] for line in schema_errors(EVENT_SCHEMA, event)}
    fields = ("pointer", "thread", "lane", "result", "detail")
    texts = [(name, event.get(name)) for name in fields]
    kind = event.get("kind")
    if kind in KINDS:
        known = re.search(IDS[kind], str(event.get("id")))
        parts = (known.groupdict() or {"id": known[0]}) if known else {}
        texts += [("id", part) for part in parts.values()]
        names |= set() if known else {"id"}
    names |= {name for name, text in texts if text and not matches("", text)}
    times = {name: event.get(name) for name in ("at", "recorded_at")}
    names |= {name for name, time in times.items() if time and utc_time(time) != time}
    return sorted(names)


def public_id(value: Json) -> Json:
    """Hide a thread or run ID that must not be public.

    Returns:
        The ID, or a hash of it.
    """
    if value is None or matches(POINTER, value):
        return value
    return f"hidden-{hashlib.sha256(str(value).encode(errors='backslashreplace')).hexdigest()[:16]}"


def outcome_key(source: Json, result: Json, at: Json) -> str:
    """Name one outcome. A worker can stop more than once, so the finish time counts.

    Returns:
        The key of the outcome event.
    """
    return ":".join(str(part) for part in (source, result, utc_time(at)) if part is not None)


def utc_time(value: Json) -> str | None:
    """Write an ISO time as UTC with whole seconds.

    Returns:
        The time, or None when the value is no time or has no time zone.
    """
    try:
        moment = datetime.fromisoformat(value if isinstance(value, str) else "")
        text = moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, OverflowError):
        return None
    return text if moment.tzinfo else None


def make_event(kind: str, key: Json, lane: Json, now: str, **fields: Json) -> JsonObject:
    """Build one event.

    Args:
        kind: One of ``KINDS``.
        key: What makes the event unique within its kind.
        lane: The route or role that acted.
        now: The time of the record.
        **fields: ``at``, ``pointer``, ``result``, ``head``, ``config_version``, ``thread``,
            ``detail``.

    Returns:
        The event. An optional field with no value is left out.

    Raises:
        LoopError: Exit 1 when a value does not match the event schema or is not safe to publish.
    """
    if key is None or not str(key):
        message = f"{kind}: the row does not say which one it is"
        raise LoopError(EXIT_LOGIC, message)
    optional = ("result", "head", "config_version", "thread", "detail")
    event: JsonObject = {
        "id": f"{kind}:{key}",
        "kind": kind,
        "at": utc_time(fields.get("at")),
        "recorded_at": now,
        "lane": lane,
        "pointer": fields.get("pointer"),
        **{name: fields[name] for name in optional if fields.get(name) is not None},
    }
    if fields.get("at") is not None and event["at"] is None:
        message = f"at: {fields['at']!r} is not an ISO time with a time zone"
        raise LoopError(EXIT_LOGIC, message)
    if names := bad_fields(event):
        # The value itself stays out of the message, because it can hold a secret.
        message = f"{kind}: not a public value in {', '.join(names)}"
        raise LoopError(EXIT_LOGIC, message)
    return event


def digest(events: Iterable[JsonObject]) -> str:
    """Hash the events without their record time, so equal evidence has an equal digest.

    Returns:
        The first 16 hex characters of the hash.
    """
    rows = [{k: v for k, v in event.items() if k != "recorded_at"} for event in events]
    text = json.dumps(sorted(rows, key=lambda row: cast("str", row["id"])), sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def render(events: list[JsonObject], issue: int) -> str:
    """Write one comment body.

    Returns:
        The marker, a summary line, and one JSON block with one event per line.
    """
    kinds = ", ".join(dict.fromkeys(cast("str", event["kind"]) for event in events))
    command = f"uv run python scripts/factory/traveler.py show --issue {issue}"
    rows = ",\n".join(json.dumps(event, ensure_ascii=False) for event in events)
    summary = f"Traveler record, {len(events)} new: {kinds}. Read the whole record: `{command}`"
    return f"{MARKER}\n{summary}\n\n```json\n[\n{rows}\n]\n```\n"


def bodies(events: list[JsonObject], issue: int) -> list[str]:
    """Split events into comment bodies that each fit in one GitHub comment.

    Returns:
        The bodies.
    """
    starts = range(0, len(events), MAX_EVENTS)
    return [render(events[start : start + MAX_EVENTS], issue) for start in starts]


def read_comment(comment: JsonObject) -> list[JsonObject] | None:
    """Read the events of one issue comment.

    Returns:
        The events, or None when the comment is not part of a traveler record.

    Raises:
        LoopError: Exit 1 when the comment has the marker and cannot be trusted.
    """
    body = comment.get("body")
    if not isinstance(body, str) or body.split("\n", 1)[0].strip() != MARKER:
        return None
    user = comment.get("user")
    if not isinstance(user, dict) or user.get("login") != AUTHOR:
        message = f"the author is not {AUTHOR}"
        raise LoopError(EXIT_LOGIC, message)
    created = comment.get("created_at")
    if not created or created != comment.get("updated_at"):
        message = "the comment was edited"
        raise LoopError(EXIT_LOGIC, message)
    blocks = _BLOCK.findall(body)
    if len(blocks) != 1:
        message = f"the comment holds {len(blocks)} json blocks, not one"
        raise LoopError(EXIT_LOGIC, message)
    try:
        rows = load_json_strict(blocks[0])
    except ValueError as exc:
        message = "the json block is not valid"
        raise LoopError(EXIT_LOGIC, message) from exc
    problems = schema_errors({"type": "array", "minItems": 1, "items": EVENT_SCHEMA}, rows)
    if problems:
        message = f"the events break the schema at {problems[0].split(':', 1)[0]}"
        raise LoopError(EXIT_LOGIC, message)
    events = cast("list[JsonObject]", rows)
    if names := {name for event in events for name in bad_fields(event)}:
        message = f"an event holds a value that is not public in {', '.join(sorted(names))}"
        raise LoopError(EXIT_LOGIC, message)
    return events


def fold(comments: Iterable[JsonObject]) -> Record:
    """Join the events of an issue.

    A later event with the same ID fills an empty value. When it changes a value, the
    later value counts and the change is listed as a conflict.

    Returns:
        The events in time order, the conflicts, and the comments that were not used.
    """
    rejected: list[JsonObject] = []
    rows: list[JsonObject] = []
    for comment in comments:
        try:
            rows.extend(read_comment(comment) or [])
        except LoopError as exc:
            rejected.append({"comment": comment.get("html_url"), "reason": exc.message})
    conflicts: list[JsonObject] = []
    joined: dict[str, JsonObject] = {}
    for row in sorted(rows, key=lambda event: cast("str", event["recorded_at"])):
        name = cast("str", row["id"])
        known = joined.setdefault(name, row)
        changed = differences(known, row)
        conflicts.extend(
            {"id": name, "field": field, "from": known[field], "to": row[field]}
            for field in changed
        )
        first = {"recorded_at": known["recorded_at"]}
        joined[name] = {**known, **{k: v for k, v in row.items() if v is not None}, **first}
    events = _in_time_order(joined.values())
    last = max((cast("str", row["recorded_at"]) for row in rows), default=None)
    return Record(events, conflicts, rejected, last)


def _in_time_order(events: Iterable[JsonObject]) -> list[JsonObject]:
    # A PR with no time comes before the first event that points at it.
    rows = list(events)
    order = {kind: index for index, kind in enumerate(KINDS)}
    pages: dict[str, list[str]] = {}
    for row in rows:
        if page := re.match(rf"{re.escape(REPO_URL)}/pull/\d+", cast("str", row["pointer"] or "")):
            times = pages.setdefault(page[0], [])
            times.append(cast("str", row["at"] or row["recorded_at"]))

    def moment(row: JsonObject) -> tuple[str, int]:
        kind, time = cast("str", row["kind"]), cast("str", row["at"] or row["recorded_at"])
        if kind == "pr" and row["at"] is None:
            time = min(pages.get(cast("str", row["pointer"]), [time]))
        return time, order[kind]

    return sorted(rows, key=moment)


def differences(known: JsonObject, new: JsonObject) -> list[str]:
    """Compare two events with the same ID.

    Returns:
        Each field where both events have a value and the values differ.
    """
    return [
        name
        for name, value in new.items()
        if name != "recorded_at"
        and value is not None
        and known.get(name) is not None
        and known[name] != value
    ]


def unrecorded(record: Record, events: Iterable[JsonObject]) -> list[JsonObject]:
    """Pick the events that add something to a record.

    A state record never overwrites a recorded value. It adds an event, or fills an empty
    value. A correction is a decision, so it goes through the ``record`` command.

    Returns:
        The events to post, each with the recorded values.
    """
    known = {event["id"]: event for event in record.events}
    stored = {
        name: {k: v for k, v in event.items() if v is not None and k != "recorded_at"}
        for name, event in known.items()
    }
    merged = [{**event, **stored.get(event["id"], event)} for event in events]
    return [
        event
        for event in merged
        if event["id"] not in known
        or {**known[event["id"]], "recorded_at": None} != {**event, "recorded_at": None}
    ]


def _key(event: JsonObject) -> str:
    return cast("str", event["id"]).split(":", 1)[1]


def _thread_of(start: JsonObject) -> str | None:
    # The run ID of T3 holds the thread when no field names it.
    known = _RUN.search(cast("str", start["id"]))
    return cast("str | None", start.get("thread")) or (unquote(known[1]) if known else None)


def _launch_gaps(dispatches: list[JsonObject], starts: list[JsonObject]) -> list[str]:
    if not dispatches:
        return ["no dispatch: the record starts late"]
    threads = [_thread_of(event) for event in starts]
    silent = [cast("str", event["id"]) for event in dispatches if _key(event) not in threads]
    # A run start that names no thread can belong to any dispatch.
    missing = len(silent) - threads.count(None)
    return [f"no run start for {missing} of these: {', '.join(silent)}"] if missing > 0 else []


def _merge_gaps(by_kind: dict[str, list[JsonObject]]) -> list[str]:
    merged = any(event.get("result") == "merged" for event in by_kind["outcome"])
    absent = [kind for kind in ("pr", "merge") if merged and not by_kind[kind]]
    judged = {event.get("head") for event in by_kind["verdict"]}
    return [
        *(f"merged with no {kind} event" for kind in absent),
        *(
            f"{event['id']} has no verdict for its head commit"
            if event.get("head")
            else f"{event['id']} names no head commit"
            for event in by_kind["merge"]
            if event.get("head") is None or event["head"] not in judged
        ),
    ]


def _exception_gaps(by_kind: dict[str, list[JsonObject]]) -> list[str]:
    ended = max((cast("str", e["at"] or e["recorded_at"]) for e in by_kind["outcome"]), default="")
    closed = {_key(event) for event in by_kind["exception_exit"]}
    entries = {
        _key(event): cast("str", event["at"] or event["recorded_at"])
        for event in by_kind["exception_enter"]
    }
    # A row that opened again was closed before, also when no sync saw its exit.
    newest = {}
    for key in sorted(entries):
        row = re.sub(rf":{_TIME}$", "", key)
        newest[row if row in entries else key] = key
    return [
        f"exception {key} has no exit, and the work has an outcome"
        for key in newest.values()
        if key not in closed and entries[key] <= ended
    ]


def find_gaps(events: list[JsonObject]) -> list[str]:
    """Compare a record with what a complete one of this issue would hold.

    Returns:
        One line per gap.
    """
    if not events:
        return ["no traveler record on this issue"]
    by_kind = {kind: [event for event in events if event["kind"] == kind] for kind in KINDS}
    untimed = [
        f"{event['id']} has no time, so its place in the list is not sure"
        for kind in ("dispatch", "run_start", "merge")
        for event in by_kind[kind]
        if event["at"] is None
    ]
    launches = _launch_gaps(by_kind["dispatch"], by_kind["run_start"])
    return [*launches, *untimed, *_merge_gaps(by_kind), *_exception_gaps(by_kind)]
