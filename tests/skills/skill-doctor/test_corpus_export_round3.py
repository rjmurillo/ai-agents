"""Corpus export regressions from the third PR 7870 review round."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import session_corpus
import session_corpus_sources
from corpus_export_helpers import NOW, read_rows, run
from session_corpus import CorpusCapture
from test_corpus_export import make_gemini_home

EPOCH_SECONDS = (NOW - timedelta(hours=3)).timestamp()
EPOCH_MILLIS = int(EPOCH_SECONDS * 1000)


def _is_iso(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    return datetime.fromisoformat(value).tzinfo is not None


def test_capture_converts_epoch_seconds_to_iso() -> None:
    capture = CorpusCapture()
    capture.record("user", "hello", 1_767_323_045)
    assert capture.rows[0]["ts"] == "2026-01-02T03:04:05+00:00"


def test_capture_converts_epoch_milliseconds_to_iso() -> None:
    capture = CorpusCapture()
    capture.record("user", "hello", 1_767_323_045_000)
    assert capture.rows[0]["ts"] == "2026-01-02T03:04:05+00:00"


def test_capture_keeps_iso_string_and_none() -> None:
    capture = CorpusCapture()
    capture.record("user", "a", "2026-01-02T03:04:05+00:00")
    capture.record("user", "b", None)
    assert capture.rows[0]["ts"] == "2026-01-02T03:04:05+00:00"
    assert capture.rows[1]["ts"] is None


@pytest.mark.parametrize("bad", [True, float("inf"), 1e300, -1e300])
def test_capture_drops_an_unconvertible_number(bad: object) -> None:
    capture = CorpusCapture()
    capture.record("user", "hello", bad)
    assert capture.rows[0]["ts"] is None


@pytest.mark.parametrize(
    "stamp",
    [pytest.param(EPOCH_SECONDS, id="seconds"), pytest.param(EPOCH_MILLIS, id="millis")],
)
def test_gemini_numeric_timestamp_exports_an_iso_string(tmp_path: Path, stamp: float) -> None:
    gemini = make_gemini_home(
        tmp_path, [{"type": "USER_INPUT", "content": "q", "timestamp": stamp}]
    )
    result = run(
        tmp_path, "--harness", "gemini", "--all-conversations", "--gemini-home", str(gemini),
        "--out", str(tmp_path / "report"), "--export-corpus", str(tmp_path / "c.jsonl"),
    )  # fmt: skip
    assert result.returncode == 0, result.stderr
    rows = read_rows(tmp_path / "c.jsonl")
    assert len(rows) == 1
    assert _is_iso(rows[0]["ts"])
    parsed = datetime.fromisoformat(rows[0]["ts"]).astimezone(timezone.utc)
    assert abs(parsed.timestamp() - EPOCH_SECONDS) < 1


@pytest.mark.parametrize(
    "stamp",
    [pytest.param(EPOCH_SECONDS, id="seconds"), pytest.param(EPOCH_MILLIS, id="millis")],
)
def test_t3_numeric_timestamp_exports_an_iso_string(stamp: float) -> None:
    """A numeric `created_at` reaches capture when the column has numeric affinity."""
    capture = CorpusCapture()
    token = session_corpus._CAPTURE.set(capture)
    try:
        cutoff = NOW - timedelta(days=1)
        rows = [("m1", "t1", "user", stamp, json.dumps({"text": "why slow"}))]
        session_corpus_sources.parse_t3_thread("t1", "Cache work", rows, cutoff)
    finally:
        session_corpus._CAPTURE.reset(token)
    assert len(capture.rows) == 1
    assert _is_iso(capture.rows[0]["ts"])


@pytest.mark.skipif(not session_corpus._dir_fd_supported(), reason="needs dir_fd support")
def test_discard_partial_unlinks_relative_to_the_pinned_directory(tmp_path: Path) -> None:
    """An ancestor swapped for a symlink mid-run must not redirect the unlink (CWE-363)."""
    out = tmp_path / "out"
    victim_dir = tmp_path / "victim"
    victim_dir.mkdir()
    victim = victim_dir / "corpus.jsonl"
    victim.write_text("keep me", encoding="utf-8")
    target = out / "corpus.jsonl"
    stream, parent_fd = session_corpus._open_export_stream(target)
    stream.close()
    moved = tmp_path / "moved"
    out.rename(moved)
    out.symlink_to(victim_dir, target_is_directory=True)
    try:
        session_corpus.discard_partial(target, parent_fd)
    finally:
        session_corpus._close_fd(parent_fd)
    assert victim.read_text(encoding="utf-8") == "keep me"
    assert not (moved / "corpus.jsonl").exists()


def test_discard_partial_without_fd_unlinks_by_path(tmp_path: Path) -> None:
    target = tmp_path / "corpus.jsonl"
    target.write_text("x", encoding="utf-8")
    session_corpus.discard_partial(target, None)
    assert not target.exists()
