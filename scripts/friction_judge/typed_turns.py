"""Read the messages a person typed to an agent, for ``corrections.py`` (issue #8207).

Two sources hold them: the T3 Code store, and the Claude Code transcripts of terminal sessions.
Each message comes with the agent text before it. Both sources are read-only, and secrets are
redacted before any text leaves this module.
"""

from __future__ import annotations

import mmap
import re
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING, NamedTuple, TypeAlias

from scripts.failure_classifier import redact_text
from scripts.friction_judge.sources import iso_z
from scripts.friction_judge.transcripts import (
    TranscriptsUnavailableError,
    is_eval_session,
    iter_records,
    transcript_files,
)

if TYPE_CHECKING:
    from collections.abc import Iterator
    from datetime import datetime
    from pathlib import Path

    from scripts.friction_judge.correction_records import TranscriptFilter
    from scripts.friction_judge.schema import JsonObject, JsonValue

# A session name, or the time and text of a message.
SessionMark: TypeAlias = "str | tuple[str, str]"

CONTEXT_MESSAGES = 3
MAX_TEXT = 2000
_TYPED_MARK = re.compile(rb'"promptSource"\s*:\s*"typed"|"kind"\s*:\s*"human"')

_T3_PROJECT = "SELECT 1 FROM projection_projects WHERE title = ?"
_T3_TYPED = """
SELECT m.thread_id, m.created_at, json_extract(m.payload_json, '$.text')
FROM orchestration_v2_projection_messages AS m
JOIN orchestration_v2_projection_threads AS t ON t.thread_id = m.thread_id
JOIN projection_projects AS p ON p.project_id = t.project_id
WHERE m.role = 'user' AND json_extract(m.payload_json, '$.createdBy') = 'user'
  AND m.created_at >= ? AND m.created_at < ? AND p.title = ?
ORDER BY m.created_at
"""
_T3_BEFORE = """
SELECT json_extract(payload_json, '$.text')
FROM orchestration_v2_projection_messages
WHERE thread_id = ? AND role = 'assistant' AND created_at < ?
ORDER BY created_at DESC LIMIT ?
"""


class CorrectionsError(Exception):
    """A step cannot continue. ``code`` is the exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


class Turn(NamedTuple):
    """One message a person typed, with the agent text before it."""

    source: str
    session: str
    timestamp: str
    text: str
    before: list[str]


def _clip(text: str) -> str:
    return redact_text(text)[:MAX_TEXT]


def _project_turns(db: sqlite3.Connection, project: str, since: str, until: str) -> list[Turn]:
    if not db.execute(_T3_PROJECT, (project,)).fetchone():
        message = f"the T3 store has no project {project}"
        raise CorrectionsError(message, 3)
    turns = []
    for thread, stamp, text in db.execute(_T3_TYPED, (since, until, project)).fetchall():
        newest_first = db.execute(_T3_BEFORE, (thread, stamp, CONTEXT_MESSAGES)).fetchall()
        before = [_clip(said or "") for (said,) in reversed(newest_first)]
        turns.append(Turn("t3", str(thread), stamp, _clip(text or ""), before))
    return turns


def t3_turns(store: Path, project: str, since: str, until: str) -> list[Turn]:
    """Messages typed in T3 Code threads of ``project``. The store is opened read-only.

    Returns:
        The typed messages, oldest first.

    Raises:
        CorrectionsError: The store is absent, cannot be read, or lacks the project.
    """
    if not store.is_file():
        message = f"no T3 store at {store}"
        raise CorrectionsError(message, 3)
    uri = f"{store.resolve().as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db:
            # Half of an emoji is not UTF-8. The default decoder stops there and quotes the message.
            db.text_factory = lambda raw: raw.decode("utf-8", "replace")
            return _project_turns(db, project, since, until)
    except sqlite3.Error as exc:
        # Only an error of SQLite itself has a name. Another one can hold a stored value.
        reason = exc if hasattr(exc, "sqlite_errorname") else type(exc).__name__
        message = f"cannot read the T3 store: {reason}"
        raise CorrectionsError(message, 3) from exc


def _text(content: JsonValue) -> str:
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    texts = (b.get("text") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
    return "\n".join(text for text in texts if isinstance(text, str))


def _said(record: JsonObject) -> str:
    message = record.get("message")
    return _text(message.get("content")).strip() if isinstance(message, dict) else ""


def _from_person(row: JsonObject) -> bool:
    origin = row.get("origin")
    return isinstance(origin, dict) and origin.get("kind") == "human"


def _typed(record: JsonObject) -> str:
    # Claude Code marks a terminal prompt "typed". One sent while the agent works is a "queued"
    # record or a queued_command attachment, and other senders use those too. A T3 prompt reads
    # "sdk" whether a person or an agent wrote it, so those come from the T3 store.
    if "forkedFrom" in record:
        return ""
    source, queued = record.get("promptSource"), record.get("attachment")
    if record.get("type") == "user":
        typed = source == "typed" or (source == "queued" and _from_person(record))
        return _said(record) if typed else ""
    if isinstance(queued, dict) and queued.get("type") == "queued_command":
        return _text(queued.get("prompt")).strip() if _from_person(queued) else ""
    return ""


def _may_hold_typed(path: Path) -> bool:
    # Transcripts reach gigabytes and few hold a typed message, so scan the bytes before
    # decoding any line. An empty file cannot be mapped.
    if path.stat().st_size == 0:
        return False
    with path.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return _TYPED_MARK.search(data) is not None


def session_turns(path: Path, since: str, until: str) -> Iterator[Turn]:
    """Messages typed at a terminal in one Claude Code transcript.

    Yields:
        Each typed message in the window.
    """
    before: list[str] = []
    for record in iter_records(path):
        if record.get("type") == "assistant":
            if text := _said(record):
                before = [*before, _clip(text)][-CONTEXT_MESSAGES:]
        elif (text := _typed(record)) and since <= str(record.get("timestamp") or "") < until:
            yield Turn("claude", path.stem, str(record["timestamp"]), _clip(text), before)


def _origins(path: Path) -> set[str]:
    # A copied record names the session it came from.
    links = (record.get("forkedFrom") for record in iter_records(path))
    return {
        str(link["sessionId"]) for link in links if isinstance(link, dict) and "sessionId" in link
    }


def claude_turns(root: Path, config: TranscriptFilter, since: datetime, until: str) -> list[Turn]:
    """Messages typed at a terminal in the factory's Claude Code sessions.

    Returns:
        The typed messages, by file and then by time.

    Raises:
        CorrectionsError: ``root`` holds no transcript of the project that changed in the window.
    """
    try:
        files = transcript_files(root, config["slug_contains"], since)
    except TranscriptsUnavailableError as exc:
        raise CorrectionsError(exc.reason, 3) from exc
    # No file is not the same as no message. The root is probably wrong.
    if not files:
        message = f"no transcript changed in the window under {root}"
        raise CorrectionsError(message, 3)
    prefixes, patterns = config["exclude_branch_prefixes"], config["exclude_cwd_patterns"]
    # A resumed session can be a copy of another one under a new id. Its old messages keep their
    # times, and can name their source. So files that share a message or a source are one session.
    groups: list[tuple[set[SessionMark], list[Turn]]] = []
    for path in files:
        if _may_hold_typed(path) and not is_eval_session(path, prefixes, patterns):
            turns = list(session_turns(path, iso_z(since), until))
            marks: set[SessionMark] = {
                path.stem,
                *_origins(path),
                *((t.timestamp, t.text) for t in turns),
            }
            same = [group for group in groups if group[0] & marks]
            groups = [group for group in groups if not group[0] & marks]
            marks = marks.union(*(group[0] for group in same))
            groups.append((marks, [*(t for group in same for t in group[1]), *turns]))
    found = {
        (turn.timestamp, turn.text): turn._replace(session=turns[0].session)
        for _, turns in groups
        for turn in turns
    }
    return list(found.values())
