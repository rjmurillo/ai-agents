#!/usr/bin/env python3
"""Prefilter regressions from the third PR 7870 review round."""

from __future__ import annotations

import sys
from pathlib import Path

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)
THIS_DIR = str(Path(__file__).resolve().parent)
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

from claude_skills_import import import_skill_script
from test_prefilter import STRONG_TEXT, kept, row

prefilter = import_skill_script(
    ".claude/skills/panning-for-gold/scripts/prefilter.py", "panning_prefilter_round3"
)

LATE_CONTRADICTION = "It was surprising and it contradicts the docs: 5 vs 50 ms."


def _long_paragraph(late: str = LATE_CONTRADICTION) -> str:
    return "baseline 10ms. " + "padding " * 160 + late


# ---- duplicate text keeps a searchable locator ----


def test_duplicate_keeps_searchable_locator_after_label(tmp_path: Path) -> None:
    rows = [
        row(STRONG_TEXT, path="t3:thread-1", line="m1"),
        row(STRONG_TEXT, path="/s/a.jsonl", line=7),
    ]
    result = kept(tmp_path, rows)
    assert len(result) == 1
    assert result[0]["path"] == "/s/a.jsonl"
    assert result[0]["line"] == 7


def test_duplicate_keeps_first_searchable_locator(tmp_path: Path) -> None:
    rows = [
        row(STRONG_TEXT, path="/s/first.jsonl", line=2),
        row(STRONG_TEXT, path="/s/second.jsonl", line=9),
    ]
    result = kept(tmp_path, rows)
    assert [r["path"] for r in result] == ["/s/first.jsonl"]


def test_duplicate_label_after_searchable_keeps_searchable(tmp_path: Path) -> None:
    rows = [
        row(STRONG_TEXT, path="/s/a.jsonl", line=3),
        row(STRONG_TEXT, path="t3:thread-1", line="m1"),
    ]
    result = kept(tmp_path, rows)
    assert result[0]["path"] == "/s/a.jsonl"


def test_duplicate_of_two_labels_keeps_first(tmp_path: Path) -> None:
    rows = [
        row(STRONG_TEXT, path="t3:thread-1", line="m1"),
        row(STRONG_TEXT, path="t3:thread-2", line="m2"),
    ]
    result = kept(tmp_path, rows)
    assert [r["path"] for r in result] == ["t3:thread-1"]


def test_database_path_is_not_searchable() -> None:
    assert not prefilter.is_searchable_path("/s/state.vscdb")
    assert not prefilter.is_searchable_path("t3:thread-1")
    assert prefilter.is_searchable_path("/s/a.jsonl")
    assert prefilter.is_searchable_path("C:\\s\\a.JSONL")


# ---- a later slice in a long paragraph reaches admission ----


def test_later_contradiction_in_long_paragraph_is_kept(tmp_path: Path) -> None:
    result = kept(tmp_path, [row(_long_paragraph())])
    assert len(result) == 1
    assert "contradicts the docs" in result[0]["text"]
    assert len(result[0]["text"]) <= prefilter.WINDOW_MAX_CHARS


def test_long_paragraph_with_no_qualifying_slice_is_still_dropped(tmp_path: Path) -> None:
    text = "baseline 10ms. " + "padding " * 160 + "measured 3 s."
    assert kept(tmp_path, [row(text)]) == []


def test_slice_search_is_bounded() -> None:
    paragraph = "baseline 10ms. " * 20_000
    pieces = list(prefilter.signal_slices(paragraph))
    assert len(pieces) <= prefilter.MAX_SLICE_TRIES
    window = prefilter.fit_window("", paragraph, "", "assistant")
    assert len(window) <= prefilter.WINDOW_MAX_CHARS


def test_fit_window_without_role_keeps_first_slice() -> None:
    paragraph = _long_paragraph()
    window = prefilter.fit_window("", paragraph, "")
    assert window.startswith("baseline 10ms.")


# ---- Phase D memory text never claims an unfiled issue ----


def test_tracking_line_names_an_issue_candidate_only() -> None:
    lens = Path(prefilter.__file__).resolve().parents[1] / "references" / "contradiction-lens.md"
    text = lens.read_text(encoding="utf-8")
    assert "is tracked in the issue linked" not in text
    assert "issue candidate. No issue exists until the user approves" in text
