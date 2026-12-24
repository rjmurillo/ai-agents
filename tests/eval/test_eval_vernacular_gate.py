"""Tests for the vernacular-gate eval runner (issue #8342)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.eval import eval_vernacular_gate as runner
from tests.lib.expectations import expect, expect_equal


def _case(**changes: Any) -> dict[str, Any]:
    case = {
        "id": "c1",
        "split": "dev",
        "text": "A crucial line.\n",
        "changed": [1],
        "expect": [[1, "banned_word"]],
        "literal": [],
    }
    return {**case, **changes}


def _write(path: Path, cases: list[dict[str, Any]]) -> str:
    path.write_text("".join(json.dumps(case) + "\n" for case in cases), encoding="utf-8")
    return str(path)


def test_score_counts_hits_misses_and_false_alarms() -> None:
    def finder(_text: str, _changed: set[int]) -> list[tuple[int, str]]:
        return [(1, "banned_word"), (1, "banned_word")]

    row = runner.score([_case(expect=[[1, "banned_word"], [2, "em_dash"]])], finder)
    expect_equal((row["hits"], row["misses"], row["false_alarms"], row["f1"]), (1, 1, 1, 0.5))


def test_a_checkout_with_no_gate_misses_every_tell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    corpus = _write(tmp_path / "c.jsonl", [_case()])
    expect_equal(runner.main(["--corpus", corpus, "--root", str(tmp_path)]), 0)
    out = capsys.readouterr().out
    expect("gate: none" in out and "misses=1 false_alarms=0 f1=0.000" in out, out)


def test_the_gate_holds_its_recorded_score() -> None:
    """The floors are the scores in evals/vernacular-gate/README.md."""
    cases = runner.load_corpus(runner.CORPUS)
    finder = runner.load_finder(runner.ROOT)
    rows = {s: runner.score([c for c in cases if c["split"] == s], finder) for s in runner.SPLITS}
    expect(rows["dev"]["f1"] >= 0.967, str(rows["dev"]))
    expect(rows["heldout"]["f1"] >= 0.99, str(rows["heldout"]))


@pytest.mark.parametrize(
    "cases",
    [[], [_case(split="other")], [_case(), _case()], [{"id": "c1"}]],
    ids=["empty", "split", "repeat", "fields"],
)
def test_a_bad_corpus_exits_2(tmp_path: Path, cases: list[dict[str, Any]]) -> None:
    expect_equal(runner.main(["--corpus", _write(tmp_path / "c.jsonl", cases)]), 2)


def test_show_lists_wrong_answers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    corpus = _write(tmp_path / "c.jsonl", [_case()])
    runner.main(["--corpus", corpus, "--root", str(tmp_path), "--show", "dev"])
    expect("c1: missed banned_word at line 1" in capsys.readouterr().out, "no miss listed")
