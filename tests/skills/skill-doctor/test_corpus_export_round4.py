"""Corpus export regressions from the fourth PR 7870 review round."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path

import pytest
import session_corpus
from corpus_export_helpers import OLD, read_rows, run
from session_corpus import CorpusCapture, CorpusExporter
from test_corpus_export import export_args, make_claude_home


def _export(capture: CorpusCapture, meta: dict[str, object]) -> list[dict[str, object]]:
    stream = io.StringIO()
    CorpusExporter(stream, capture, Path("unused")).write_session("gemini", meta, "f.jsonl")
    return [json.loads(line) for line in stream.getvalue().splitlines()]


@pytest.mark.parametrize("started", [1e300, -1e300, True, None])
def test_unparseable_session_start_falls_back_to_an_empty_ts(started: object) -> None:
    capture = CorpusCapture()
    capture.record("user", "hello", None)
    rows = _export(capture, {"id": "s1", "started_at": started})
    assert rows[0]["ts"] == ""


def test_numeric_session_start_becomes_an_iso_fallback() -> None:
    capture = CorpusCapture()
    capture.record("user", "hello", None)
    rows = _export(capture, {"id": "s1", "started_at": 1_767_323_045})
    assert rows[0]["ts"] == "2026-01-02T03:04:05+00:00"


def test_message_ts_wins_over_the_session_start() -> None:
    capture = CorpusCapture()
    capture.record("user", "hello", "2026-02-02T00:00:00+00:00")
    rows = _export(capture, {"id": "s1", "started_at": 1_767_323_045})
    assert rows[0]["ts"] == "2026-02-02T00:00:00+00:00"


def test_lone_surrogate_is_replaced_and_valid_unicode_is_kept(tmp_path: Path) -> None:
    capture = CorpusCapture()
    capture.record("user", "bad \ud800 mark, ok é \U0001f600", OLD)
    target = tmp_path / "c.jsonl"
    with target.open("w", encoding="utf-8", newline="\n") as stream:
        CorpusExporter(stream, capture, target).write_session("gemini", {"id": "s"}, "f")
    text = read_rows(target)[0]["text"]
    assert text == "bad � mark, ok é \U0001f600"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_dangling_transcript_link_to_the_corpus_is_refused(tmp_path: Path) -> None:
    home = make_claude_home(tmp_path)
    probe = run(tmp_path, *export_args(tmp_path, home, "probe.jsonl"), "--all-conversations")
    assert probe.returncode == 0, probe.stderr
    name = next((tmp_path / "report" / "transcripts").glob("*.md")).name
    (tmp_path / "report" / "transcripts" / name).unlink()
    (tmp_path / "report" / "inventory.json").unlink()
    corpus = tmp_path / "corpus.jsonl"
    try:
        (tmp_path / "report" / "transcripts" / name).symlink_to(corpus)
    except OSError:
        pytest.skip("symlink creation not permitted")
    result = run(tmp_path, *export_args(tmp_path, home), "--all-conversations")
    assert result.returncode == 2
    assert "links to the --export-corpus file" in result.stderr
    assert corpus.is_file() and not corpus.is_symlink()
    assert read_rows(corpus)[0]["role"] in {"user", "assistant"}


def test_distinct_transcript_destination_is_allowed(tmp_path: Path) -> None:
    session_corpus.refuse_transcript_collision(tmp_path / "t.md", tmp_path / "c.jsonl")
    session_corpus.refuse_transcript_collision(tmp_path / "t.md", None)
