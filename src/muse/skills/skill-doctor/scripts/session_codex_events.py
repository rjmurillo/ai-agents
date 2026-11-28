"""Codex event-record helpers for skill-doctor: completion state and event-only corpus rows.

Split from ``session_json.py`` to keep that module under the file-size ceiling.

Copyright (c) 2026 Denver Technologies, Inc. MIT license, see ../LICENSE.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from session_common import SessionState, looks_injected, record_collection_issue

EVENT_ROLES = {"user_message": "user", "agent_message": "assistant"}


def _error_reason(info: Any) -> str:
    if isinstance(info, str) and info:
        return info
    if isinstance(info, dict) and info:
        return str(next(iter(info)))
    return "error"


def _completion(state: SessionState, payload: dict[str, Any]) -> None:
    """`task_complete.error.codex_error_info` marks a provider cutoff; a clean one resumes."""
    error = payload.get("error")
    if not error:
        state.resume()
        return
    if not isinstance(error, dict):
        state.terminate("error", str(error))
        return
    state.terminate(_error_reason(error.get("codex_error_info")), str(error.get("message") or ""))


def codex_event(
    state: SessionState,
    payload: dict[str, Any],
    events: dict[str, int],
    pending: dict[str, list[tuple[Any, str, Any]]] | None,
    stamp: tuple[Any, Any],
) -> None:
    """Count one event record. `pending` is None when no corpus capture is active."""
    kind = payload.get("type")
    if not isinstance(kind, str):
        record_collection_issue("malformed_records")
        return
    if kind in EVENT_ROLES:
        role = EVENT_ROLES[kind]
        events[role] += 1
        text = payload.get("message")
        if pending is None:
            return
        if isinstance(text, str) and text.strip() and not (role == "user" and looks_injected(text)):
            pending[role].append((stamp[0], text, stamp[1]))
    elif kind == "task_complete":
        _completion(state, payload)


def codex_event_only_rows(capture: Any, pending: dict[str, list[tuple[Any, str, Any]]]) -> None:
    """Export event text that has no matching `response_item` row, one turn at a time.

    Older rollouts mirror each turn as a `response_item` and an event. A pending
    event matches one captured row with the same role and text and is dropped.
    An unmatched event is a turn of its own and is kept.
    """
    if capture is None:
        return
    unmatched = Counter((row["role"], row["text"].strip()) for row in capture.rows)
    added = False
    for role, rows in pending.items():
        for line, text, ts in rows:
            key = (role, text.strip())
            if unmatched[key] > 0:
                unmatched[key] -= 1
                continue
            capture.record_at(line, role, text, ts)
            added = True
    if added:
        capture.rows.sort(key=lambda row: row["line"] if isinstance(row["line"], int) else 0)
