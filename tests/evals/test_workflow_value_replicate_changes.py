"""Tests for the verdict-change sentences of the replication summary."""

from __future__ import annotations

from evals.workflow_value.wv_replicate_tables import changed_sentence
from tests.evals.workflow_value_replicate_support import FREEZE_2, make_run, rows_of, with_tags
from tests.require_support import require as verify

TRACK_NONE = "Tracks: 0 of 2 verdicts changed (toolkit 2, lean 0)."


def _runs(first: list, second: list) -> list:
    return [make_run("run 1", first), make_run("run 2", second, FREEZE_2)]


def test_no_change_says_zero_for_tracks_and_has_no_tag_sentence() -> None:
    text = changed_sentence(_runs(rows_of(), rows_of()))
    verify(text.startswith(TRACK_NONE), text)
    verify("Task tags" not in text, text)
    verify("left out" not in text, text)


def test_one_track_change_is_counted_and_named_with_both_verdicts() -> None:
    text = changed_sentence(_runs(rows_of(toolkit=500), rows_of(toolkit=1000)))
    named = "claude t1 toolkit (wins to ties)"
    verify("Tracks: 2 of 2 verdicts changed (toolkit 2, lean 0): " + named in text, text)
    verify("Task tags" not in text, text)


def test_one_tag_change_is_counted_apart_from_the_tracks() -> None:
    first = with_tags(make_run("run 1", rows_of()), {("claude", "toolkit", "judgment"): "wins"})
    second = with_tags(
        make_run("run 2", rows_of(), FREEZE_2), {("claude", "toolkit", "judgment"): "loses"}
    )
    text = changed_sentence([first, second])
    verify("Task tags: 1 of 1 verdicts changed (toolkit 1, lean 0): " in text, text)
    verify("claude judgment toolkit (wins to loses)." in text, text)
    verify(TRACK_NONE in text, text)


def test_a_tag_that_does_not_change_is_not_named() -> None:
    both = [
        with_tags(make_run(label, rows_of(), *sha), {("claude", "lean", "procedure"): "ties"})
        for label, sha in (("run 1", ()), ("run 2", (FREEZE_2,)))
    ]
    text = changed_sentence(both)
    verify("Task tags: 0 of 1 verdicts changed (toolkit 0, lean 1)." in text, text)


def test_a_cell_with_no_reading_in_both_runs_is_left_out_and_counted() -> None:
    off = rows_of(codex_toolkit_accepted=False)
    text = changed_sentence(_runs(off, off))
    verify("Tracks: 0 of 1 verdicts changed (toolkit 1, lean 0)." in text, text)
    verify("Cells with no reading in either run, left out: 1." in text, text)


def test_a_reading_that_only_one_run_has_counts_as_a_change() -> None:
    text = changed_sentence(_runs(rows_of(), rows_of(codex_toolkit_accepted=False)))
    verify("Tracks: 1 of 2 verdicts changed (toolkit 2, lean 0): codex t1 toolkit" in text, text)
    verify("(wins to no reading)" in text, text)
