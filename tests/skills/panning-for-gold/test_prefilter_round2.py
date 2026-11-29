#!/usr/bin/env python3
"""Prefilter regressions from the second PR 7870 review round."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)
THIS_DIR = str(Path(__file__).resolve().parent)
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

from claude_skills_import import import_skill_script
from test_prefilter import STRONG_TEXT, kept, row, write_corpus

prefilter = import_skill_script(
    ".claude/skills/panning-for-gold/scripts/prefilter.py", "panning_prefilter_round2"
)
pan = import_skill_script(".claude/skills/panning-for-gold/scripts/pan.py", "panning_pan_round2")


# ---- thread 8: a signal and its number stay together ----


def test_fit_window_keeps_a_number_that_precedes_a_late_signal() -> None:
    paragraph = "padding " * 125 + "took 12 ms. " + "padding " * 80 + "It was surprising."
    paragraph += " padding" * 200
    window = prefilter.fit_window("", paragraph, "")
    assert len(window) <= prefilter.WINDOW_MAX_CHARS
    assert "12 ms" in window
    assert "surprising" in window


def test_fit_window_keeps_a_number_that_follows_an_early_signal() -> None:
    paragraph = "It was surprising. " + "padding " * 100 + "The result was 30/30 here. "
    paragraph += "padding " * 200
    window = prefilter.fit_window("", paragraph, "")
    assert "surprising" in window
    assert "30/30" in window


def test_fit_window_drops_when_signal_and_number_cannot_share_the_cap() -> None:
    paragraph = "It was surprising. " + "padding " * 400 + "The result was 30/30 here."
    window = prefilter.fit_window("", paragraph, "")
    assert len(window) <= prefilter.WINDOW_MAX_CHARS
    assert not (prefilter.SIG.search(window) and prefilter.NUM.search(window))


def test_row_with_number_before_late_signal_is_kept(tmp_path: Path) -> None:
    text = "padding " * 125 + "took 12 ms. " + "padding " * 80 + "It was surprising. "
    text += "padding " * 200
    result = kept(tmp_path, [row(text)])
    assert len(result) == 1
    assert "12 ms" in result[0]["text"]


# ---- thread 9: numeric signs are part of the key ----


def test_dedupe_key_separates_a_drop_from_a_gain() -> None:
    drop = prefilter.dedupe_key("The probe was surprising: latency moved -10% overall.")
    gain = prefilter.dedupe_key("The probe was surprising: latency moved +10% overall.")
    bare = prefilter.dedupe_key("The probe was surprising: latency moved 10% overall.")
    assert len({drop, gain, bare}) == 3


def test_dedupe_key_treats_a_range_hyphen_as_punctuation() -> None:
    assert prefilter.dedupe_key("scored 3-5 here") == prefilter.dedupe_key("scored 3 5 here")


def test_dedupe_key_separates_a_unicode_minus() -> None:
    plain = prefilter.dedupe_key("moved 10% overall")
    minus = prefilter.dedupe_key("moved −10% overall")
    assert plain != minus


def test_dedupe_key_still_folds_case_and_punctuation() -> None:
    assert prefilter.dedupe_key("Moved -10%, overall!") == prefilter.dedupe_key(
        "moved -10% overall"
    )


def test_a_drop_and_a_gain_both_survive_dedupe(tmp_path: Path) -> None:
    base = (
        "It was surprising: the probe scored {} on 30 of 30 runs against the baseline, "
        "as logged today."
    )
    rows = [row(base.format("-10%"), line=1), row(base.format("+10%"), line=2)]
    assert len(kept(tmp_path, rows)) == 2


# ---- thread 10: manifest and batch targets that link to the corpus ----


def _out_with_link(tmp_path: Path, name: str, hard: bool) -> tuple[Path, Path]:
    corpus = write_corpus(tmp_path, [row(STRONG_TEXT)])
    out = tmp_path / "out"
    out.mkdir()
    link = out / name
    try:
        if hard:
            os.link(corpus, link)
        else:
            link.symlink_to(corpus)
    except (OSError, NotImplementedError):
        pytest.skip("links unavailable")
    return corpus, out


@pytest.mark.parametrize("hard", [False, True])
def test_manifest_linked_to_the_corpus_is_refused(tmp_path: Path, hard: bool) -> None:
    corpus, out = _out_with_link(tmp_path, "manifest.json", hard)
    before = corpus.read_text(encoding="utf-8")
    with pytest.raises(OSError, match="overwrite"):
        prefilter.run_prefilter(corpus, "contradiction", out, 90_000)
    assert corpus.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("hard", [False, True])
def test_batch_file_linked_to_the_corpus_is_refused(tmp_path: Path, hard: bool) -> None:
    corpus, out = _out_with_link(tmp_path, "batch-000.jsonl", hard)
    before = corpus.read_text(encoding="utf-8")
    with pytest.raises(OSError, match="overwrite"):
        prefilter.run_prefilter(corpus, "contradiction", out, 90_000)
    assert corpus.read_text(encoding="utf-8") == before


def test_cli_reports_a_linked_manifest_as_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus, out = _out_with_link(tmp_path, "manifest.json", hard=False)
    code = pan.main(
        ["prefilter", "--corpus", str(corpus), "--lens", "contradiction", "--out", str(out)]
    )
    assert code == 2
    assert "overwrite" in capsys.readouterr().err
    assert json.loads(corpus.read_text(encoding="utf-8").splitlines()[0])["role"] == "assistant"


def test_unrelated_manifest_in_the_output_dir_is_still_overwritten(tmp_path: Path) -> None:
    corpus = write_corpus(tmp_path, [row(STRONG_TEXT)])
    out = tmp_path / "out"
    out.mkdir()
    (out / "manifest.json").write_text("{}", encoding="utf-8")
    prefilter.run_prefilter(corpus, "contradiction", out, 90_000)
    assert (
        json.loads((out / "manifest.json").read_text(encoding="utf-8"))["lens"] == "contradiction"
    )


# ---- thread 12: injection provenance survives windowing ----


def test_injection_opening_tag_cut_by_the_slice_still_drops_the_window(tmp_path: Path) -> None:
    body = "<system-reminder>" + "padding " * 400 + STRONG_TEXT + "</system-reminder>"
    assert kept(tmp_path, [row(body)]) == []


def test_injection_opened_several_paragraphs_earlier_drops_the_window(tmp_path: Path) -> None:
    text = (
        "<system-reminder>\n\nfirst injected paragraph of notice text here.\n\n"
        "second injected paragraph of notice text here.\n\n"
        f"{STRONG_TEXT}\n\n</system-reminder>"
    )
    assert kept(tmp_path, [row(text)]) == []


def test_injected_window_is_counted_in_the_stats(tmp_path: Path) -> None:
    body = "<system-reminder>" + "padding " * 400 + STRONG_TEXT + "</system-reminder>"
    stats = prefilter.PrefilterStats()
    prefilter.select_windows(iter([row(body)]), stats)
    assert stats.windows_injected >= 1
    assert stats.windows_kept == 0
