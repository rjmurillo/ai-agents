"""Tests for the vernacular-gate eval runner (issue #8342)."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from scripts.eval import eval_vernacular_gate as runner
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

# The scores in evals/vernacular-gate/README.md.
FLOORS = {"dev": 0.967, "heldout": 0.99}


def _case(split: str = "dev") -> runner.Case:
    return {
        "id": "c1",
        "split": split,
        "text": "A crucial line.\n",
        "changed": [1],
        "expect": [(1, "banned_word")],
        "literal": [],
    }


def _write(path: Path, cases: list[runner.Case]) -> str:
    path.write_text("".join(json.dumps(case) + "\n" for case in cases), encoding="utf-8")
    return str(path)


def test_score_counts_hits_misses_and_false_alarms() -> None:
    def finder(_text: str, _changed: set[int]) -> list[tuple[int, str]]:
        return [(1, "banned_word"), (1, "banned_word")]

    case = _case()
    case["expect"] = [(1, "banned_word"), (2, "em_dash")]
    row = runner.score([case], finder)
    expect_equal((row.hits, row.misses, row.false_alarms, row.f1), (1, 1, 1, 0.5))


def test_a_checkout_with_no_gate_misses_every_tell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus = _write(tmp_path / "c.jsonl", [_case()])
    expect_equal(runner.main(["--corpus", corpus, "--root", str(tmp_path)]), 0)
    out = capsys.readouterr().out
    expect("gate: none" in out and "misses=1 false_alarms=0 f1=0.000" in out, out)


def test_the_gate_holds_its_recorded_score() -> None:
    cases = runner.load_corpus(runner.CORPUS)
    finder = runner.load_finder(runner.ROOT)
    for split, floor in FLOORS.items():
        row = runner.score([case for case in cases if case["split"] == split], finder)
        expect(row.f1 >= floor, f"{split}: {row}")


@pytest.mark.parametrize(
    "text",
    [
        "",
        json.dumps(_case(split="other")),
        f"{json.dumps(_case())}\n{json.dumps(_case())}",
        '{"id": "c1"}',
        "not json",
    ],
    ids=["empty", "split", "repeat", "fields", "json"],
)
def test_a_bad_corpus_is_a_config_error(tmp_path: Path, text: str) -> None:
    corpus = tmp_path / "c.jsonl"
    corpus.write_text(text, encoding="utf-8")
    expect(runner.main(["--corpus", str(corpus)]) == runner.EXIT_CONFIG, "the corpus loaded")


def test_a_gate_with_no_word_list_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "path", [*sys.path])
    gate = tmp_path / runner.GATE
    gate.parent.mkdir(parents=True)
    gate.write_text("", encoding="utf-8")
    expect(runner.main(["--root", str(tmp_path)]) == runner.EXIT_CONFIG, "it scored")
    expect("cannot read" in capsys.readouterr().err, "no cause named")


def test_show_lists_wrong_answers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    corpus = _write(tmp_path / "c.jsonl", [_case()])
    runner.main(["--corpus", corpus, "--root", str(tmp_path), "--show", "dev"])
    expect("c1: missed banned_word at line 1" in capsys.readouterr().out, "no miss listed")
