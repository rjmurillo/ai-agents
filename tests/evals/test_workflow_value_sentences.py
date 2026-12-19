"""Tests for the length of the sentences that the report generates.

The release gate line and the correction text once held a sentence of more than
30 words. Each sentence now holds 25 words or fewer, and no verdict word moves.
"""

from __future__ import annotations

import re

import pytest

from evals.workflow_value import wv_report_gate, wv_score, wv_splits, wv_splits_gate
from tests.evals.test_workflow_value_run1_replay import frozen_protocol, load_rows
from tests.evals.workflow_value_support import registered
from tests.require_support import require as verify

MAX_WORDS = 25
TRACKS = ("respond-review-comments", "review-pr", "triage-pr-comments")


def _sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=\.)\s+", text.strip()) if part]


def _long(text: str) -> list[str]:
    return [s for s in _sentences(text) if len(s.split()) > MAX_WORDS]


def _reading(verdict: str) -> wv_score.Reading:
    return wv_score.Reading(verdict, 1.0, 1.0, flagged=False, note="")


def _extra(verdict: str) -> wv_splits_gate.GateExtra:
    per = {track: _reading(verdict) for track in TRACKS}
    harnesses = {"claude": per, "codex": per}
    return wv_splits_gate.GateExtra(
        harnesses, {h: _reading(verdict) for h in harnesses}, {"claude": per}
    )


def _gate(readings: dict[str, dict[str, wv_score.Reading]], extra: wv_splits_gate.GateExtra) -> str:
    return wv_splits_gate.release_gate(
        readings, "toolkit", control_holds=True, complete=True, extra=extra
    )


def test_the_correction_text_holds_no_sentence_over_the_limit() -> None:
    text = " ".join(wv_splits.CORRECTION_INTRO)
    verify(text.startswith("Human correction minutes are `NOT MEASURED`"), text[:60])
    verify(not _long(text), f"{_long(text)}")


@pytest.mark.parametrize("verdict", [wv_score.NO_READING, wv_score.TIES, wv_score.LOSES])
def test_the_gate_line_holds_no_sentence_over_the_limit_with_the_longest_readings(
    verdict: str,
) -> None:
    wins = {"claude": {"judgment": _reading(wv_score.WINS)}}
    loses = {"claude": {"judgment": _reading(wv_score.LOSES)}, "codex": wins["claude"]}
    procedure = {"claude": {"procedure": _reading(wv_score.WINS), "judgment": _reading(verdict)}}
    for readings in (wins, loses, procedure, {"claude": {"judgment": _reading(verdict)}}):
        line = _gate(readings, _extra(verdict))
        verify(not _long(line), f"{_long(line)}")


def test_the_gate_line_of_the_committed_rows_holds_no_sentence_over_the_limit() -> None:
    line = wv_report_gate.release_gate_line(
        load_rows(), frozen_protocol(), registered("tasks.json"), registered("splits.json")
    )
    verify(line.startswith("Release gate: not met."), line)
    verify(not _long(line), f"{_long(line)}")


def test_the_lean_readings_stand_in_their_own_sentence_about_the_lean_arm() -> None:
    line = _gate({"claude": {"judgment": _reading(wv_score.TIES)}}, _extra(wv_score.TIES))
    lean = [s for s in _sentences(line) if "lean" in s]
    verify(len(lean) == 1 and "lean arm" in lean[0], f"{lean}")
    verify("(lean)" not in line, line)
    toolkit = [s for s in _sentences(line) if "toolkit arm on" in s]
    verify(toolkit and not any("lean" in s for s in toolkit), f"{toolkit}")
