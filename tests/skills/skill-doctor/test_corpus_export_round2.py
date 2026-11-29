"""Corpus export regressions from the second PR 7870 review round."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import session_json
from collect_sessions import parse_codex_session
from corpus_export_helpers import NOW, OLD, read_rows, run, write_jsonl
from session_codex_events import codex_event
from session_common import SessionState
from test_corpus_export import make_gemini_home
from test_corpus_export_review_fixes import _codex, _event, _item, capturing


def test_codex_event_with_a_non_string_type_is_skipped_not_fatal(tmp_path: Path) -> None:
    path = tmp_path / "rollout.jsonl"
    bad = {"type": "event_msg", "timestamp": OLD, "payload": {"type": [], "message": "x"}}
    write_jsonl(path, _codex(bad, _event("user_message", "after the bad record")))
    with capturing() as capture:
        parse_codex_session(path, set(), False)
    assert [row["text"] for row in capture.rows] == ["after the bad record"]


@pytest.mark.parametrize("bad_type", [[], {}, 7, None])
def test_codex_event_ignores_every_unhashable_or_non_string_type(bad_type: Any) -> None:
    events = {"user": 0, "assistant": 0}
    pending: dict[str, list[Any]] = {"user": [], "assistant": []}
    codex_event(SessionState(), {"type": bad_type, "message": "m"}, events, pending, (1, OLD))
    assert events == {"user": 0, "assistant": 0}
    assert pending == {"user": [], "assistant": []}


def test_codex_event_retains_no_message_text_without_an_active_capture(tmp_path: Path) -> None:
    seen: list[Any] = []
    real = session_json.codex_event

    def spy(state: Any, payload: Any, events: Any, pending: Any, stamp: Any) -> None:
        seen.append(pending)
        real(state, payload, events, pending, stamp)

    path = tmp_path / "rollout.jsonl"
    write_jsonl(path, _codex(_event("user_message", "q"), _event("agent_message", "a")))
    original = session_json.codex_event
    session_json.codex_event = spy
    try:
        session = parse_codex_session(path, set(), False)
    finally:
        session_json.codex_event = original
    assert seen and all(not any(rows for rows in p.values()) for p in seen if p is not None)
    assert session is not None


def test_codex_event_still_counts_turns_when_pending_is_none() -> None:
    events = {"user": 0, "assistant": 0}
    codex_event(SessionState(), {"type": "user_message", "message": "q"}, events, None, (1, OLD))
    assert events["user"] == 1


def test_codex_event_only_turns_survive_when_one_item_exists(tmp_path: Path) -> None:
    path = tmp_path / "rollout.jsonl"
    write_jsonl(
        path,
        _codex(
            _item("assistant", "first answer"),
            _event("agent_message", "first answer"),
            _event("agent_message", "second answer"),
        ),
    )
    with capturing() as capture:
        parse_codex_session(path, set(), False)
    assert [(row["role"], row["text"]) for row in capture.rows] == [
        ("assistant", "first answer"),
        ("assistant", "second answer"),
    ]


def test_codex_repeated_identical_turns_match_one_for_one(tmp_path: Path) -> None:
    path = tmp_path / "rollout.jsonl"
    write_jsonl(
        path,
        _codex(
            _item("user", "again"),
            _event("user_message", "again"),
            _event("user_message", "again"),
        ),
    )
    with capturing() as capture:
        parse_codex_session(path, set(), False)
    assert [row["text"] for row in capture.rows] == ["again", "again"]


def test_export_path_through_a_dangling_report_symlink_is_refused(tmp_path: Path) -> None:
    report = tmp_path / "report"
    report.mkdir()
    external = tmp_path / "elsewhere" / "target.json"
    external.parent.mkdir()
    link = report / "inventory.json"
    try:
        link.symlink_to(external)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    result = run(
        tmp_path, "--all-conversations", "--out", str(report),
        "--export-corpus", str(link),
    )  # fmt: skip
    assert result.returncode == 2
    assert "report file" in result.stderr
    assert not external.exists()


def test_export_path_resolving_to_a_report_file_by_another_name_is_refused(
    tmp_path: Path,
) -> None:
    report = tmp_path / "report"
    report.mkdir()
    external = tmp_path / "elsewhere" / "target.json"
    external.parent.mkdir()
    try:
        (report / "audit_manifest.json").symlink_to(external)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    result = run(
        tmp_path, "--all-conversations", "--out", str(report),
        "--export-corpus", str(external),
    )  # fmt: skip
    assert result.returncode == 2
    assert not external.exists()


def test_gemini_messages_older_than_the_window_are_not_exported(tmp_path: Path) -> None:
    ancient = (NOW - timedelta(days=90)).isoformat()
    gemini = make_gemini_home(
        tmp_path,
        [
            {"type": "USER_INPUT", "content": "ancient question", "timestamp": ancient},
            {"type": "USER_INPUT", "content": "recent question", "timestamp": OLD},
            {"type": "USER_INPUT", "content": "undated question"},
        ],
    )
    result = run(
        tmp_path, "--harness", "gemini", "--all-conversations", "--days", "14",
        "--gemini-home", str(gemini),
        "--out", str(tmp_path / "report"), "--export-corpus", str(tmp_path / "c.jsonl"),
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    texts = [row["text"] for row in read_rows(tmp_path / "c.jsonl")]
    assert texts == ["recent question", "undated question"]
