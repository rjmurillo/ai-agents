#!/usr/bin/env python3
"""Prefilter regressions from the fourth PR 7870 review round."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

prefilter = import_skill_script(
    ".claude/skills/panning-for-gold/scripts/prefilter.py", "panning_prefilter_round4"
)


def test_eureka_message_survives_the_admission_gate() -> None:
    text = (
        "The docs promised faster caching. Eureka: 200 ms with caching "
        "versus 100 ms without it in the same benchmark."
    )
    assert prefilter.extract_windows(text, "assistant") == [text]


def test_preceding_numbers_survive_when_no_paragraph_follows() -> None:
    before = "context " * 100 + "30/30 versus 22/30. " + "padding " * 80
    paragraph = (
        "Surprisingly, the file map did not help; a one-line instruction "
        "worked better than the detailed guidance."
    )
    windows = prefilter.extract_windows(before + "\n\n" + paragraph, "assistant")
    assert len(windows) == 1
    assert "30/30 versus 22/30" in windows[0]
    assert len(windows[0]) <= prefilter.WINDOW_MAX_CHARS


def test_context_window_still_splits_room_when_both_sides_exist() -> None:
    window = prefilter._context_window("b" * 2000, "core", "a" * 2000)
    assert len(window) == prefilter.WINDOW_MAX_CHARS
    assert window.count("b") > 400 and window.count("a") > 400


@pytest.mark.parametrize(("first", "second"), [("1/23", "12/3"), ("1:23", "12:3")])
def test_dedupe_key_keeps_numeric_separators(first: str, second: str) -> None:
    assert prefilter.dedupe_key(f"it scored {first}") != prefilter.dedupe_key(f"it scored {second}")


def test_dedupe_key_still_folds_case_and_ordinary_punctuation() -> None:
    assert prefilter.dedupe_key("It scored 5, twice!") == prefilter.dedupe_key("it scored 5 twice")


def test_signal_paragraph_keeps_the_following_measurement() -> None:
    paragraph = "padding " * 160 + "Surprisingly, the result went the other way."
    text = paragraph + "\n\nThe run took 5 vs 50 ms in the same harness."
    windows = prefilter.extract_windows(text, "assistant")
    assert len(windows) == 1
    assert "5 vs 50 ms" in windows[0]
    assert "Surprisingly" in windows[0]


def test_signal_paragraph_keeps_the_preceding_measurement() -> None:
    paragraph = "Surprisingly, the result went the other way. " + "padding " * 160
    text = "The run took 5 vs 50 ms in the same harness.\n\n" + paragraph
    windows = prefilter.extract_windows(text, "assistant")
    assert len(windows) == 1
    assert "5 vs 50 ms" in windows[0]
    assert "Surprisingly" in windows[0]


def test_bearer_token_in_the_next_paragraph_is_redacted() -> None:
    token = "A" * 24
    text = (
        f"Surprisingly the call returned 200 ms instead of 900 ms with the header Bearer\n\n{token}"
    )
    windows = prefilter.extract_windows(text, "assistant")
    assert windows
    assert all(token not in window for window in windows)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_output_symlink_is_rejected_without_truncating_its_target(tmp_path: Path) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    try:
        (out / "manifest.json").symlink_to(victim)
    except OSError:
        pytest.skip("symlink creation not permitted")
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text("", encoding="utf-8")
    with pytest.raises(OSError):
        prefilter.run_prefilter(corpus, "contradiction", out, 1000)
    assert victim.read_text(encoding="utf-8") == "keep me"


def test_write_private_still_writes_a_new_file_with_owner_only_mode(tmp_path: Path) -> None:
    target = tmp_path / "manifest.json"
    prefilter.write_private(target, "{}\n")
    assert target.read_text(encoding="utf-8") == "{}\n"
    if os.name == "posix":
        assert target.stat().st_mode & 0o077 == 0
