"""Tests for the corpus, the log cutter, and the report of the CI failure cases (issue #8336)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from scripts.ci_diagnosis import corpus, grade, logs, report
from scripts.eval import eval_ci_diagnosis as cli
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

STAMP = "2026-12-20T10:00:00.1234567Z "


def case(case_id: str, day: str = "2026-12-10", **changed: Any) -> dict[str, Any]:
    row = {
        "id": case_id,
        "status": corpus.READY,
        "commit": "c" * 40,
        "base": "b" * 40,
        "check": "Run pytest",
        "failed_at": f"{day}T00:00:00Z",
        "class": grade.DEFECT,
        "targets": ["scripts/tool.py"],
        "proof": {"kind": "fix-commit"},
    }
    return {**row, **changed}


def attempt(case_id: str, verdict: str, **changed: Any) -> dict[str, Any]:
    row = {
        "id": case_id,
        "grader": f"g-{case_id}",
        "model": report.ADMITTING_MODEL,
        "attempt": 1,
        "verdict": verdict,
        "cost_usd": 0.5,
        "input_tokens": 100,
        "output_tokens": 10,
    }
    return {**row, **changed}


def suite_of(folder: Path, rows: list[dict[str, Any]], runs: list[dict[str, Any]]) -> Path:
    (folder / corpus.LOGS).mkdir()
    (folder / corpus.RUNS).mkdir()
    corpus.write_rows(folder / corpus.CORPUS, rows)
    for row in rows:
        (folder / corpus.LOGS / f"{row['id']}.log").write_text("boom\n", encoding="utf-8")
    corpus.write_rows(folder / corpus.RUNS / "one.jsonl", runs)
    return folder


def test_the_date_of_the_failure_sets_the_split() -> None:
    expect_equal(corpus.split_of(case("a", "2026-12-04")), corpus.DERIVE)
    expect_equal(corpus.split_of(case("a", corpus.HELDOUT_FROM)), corpus.HELDOUT)


@pytest.mark.parametrize(
    ("row", "word"),
    [
        ({"id": "a", "status": corpus.READY}, "has no commit"),
        (case("a", **{"class": "gremlin"}), "unknown class"),
        (case("a", targets=[]), "needs a target"),
        (case("a", **{"class": grade.FLAKE, "targets": []}), "needs a target"),
    ],
)
def test_an_unusable_case_is_refused(row: dict[str, Any], word: str) -> None:
    with pytest.raises(corpus.CorpusError, match=word):
        corpus.check_case(row)


def test_a_repeated_id_is_refused(tmp_path: Path) -> None:
    corpus.write_rows(tmp_path / corpus.CORPUS, [case("a"), case("a")])
    with pytest.raises(corpus.CorpusError, match="repeats"):
        corpus.load_cases(tmp_path)


def test_a_screened_row_is_no_case(tmp_path: Path) -> None:
    corpus.write_rows(tmp_path / corpus.CORPUS, [case("a"), {"id": "b", "status": "no-log"}])
    expect_equal(list(corpus.load_cases(tmp_path)), ["a"])


@pytest.mark.parametrize("text", ["not json\n", "[1]\n"])
def test_a_broken_corpus_is_a_config_error(tmp_path: Path, text: str) -> None:
    (tmp_path / corpus.CORPUS).write_text(text, encoding="utf-8")
    expect_equal(cli.main(["--suite", str(tmp_path), "report"]), cli.EXIT_CONFIG)


def test_the_excerpt_is_the_failed_step() -> None:
    raw = "\n".join(
        STAMP + line
        for line in (
            "##[group]Run setup",
            "ready",
            "##[group]Run uv run pytest",
            "tests/test_a.py .....",
            "=========== FAILURES ===========",
            "\x1b[31mE   assert 1 == 2\x1b[0m",
            "FAILED tests/test_a.py::test_one[a b] - assert 1 == 2",
            "##[error]Process completed with exit code 1.",
            "##[group]Run cleanup",
            "bye",
        )
    )
    expect_equal(
        logs.excerpt(raw).splitlines(),
        [
            "=========== FAILURES ===========",
            "E   assert 1 == 2",
            "FAILED tests/test_a.py::test_one[a b] - assert 1 == 2",
            "##[error]Process completed with exit code 1.",
        ],
    )
    expect_equal(logs.failed_tests(raw), ["tests/test_a.py::test_one[a b]"])


def test_a_long_log_keeps_both_ends_and_names_the_cut() -> None:
    raw = "\n".join(f"{STAMP}line {number}" for number in range(5000))
    text = logs.excerpt(raw, limit=1000)
    expect(text.startswith("line 0\n"), "the start is gone")
    expect(text.endswith("line 4999\n"), "the end is gone")
    expect("lines cut ...]" in text, "the cut is silent")
    expect(len(text) < 1100, f"the text has {len(text)} characters")


@pytest.mark.parametrize(
    "line",
    [
        "token " + "ghp_" + "a1B2" * 9,
        "fatal: https://bot:hunter2222a1B2@example.com/repo failed",
        "Authorization: Basic hunter2222a1B2",
        "password=hunter2222a1B2",
    ],
)
def test_a_log_loses_its_secrets(line: str) -> None:
    text = logs.excerpt(f"{STAMP}{line}\n{STAMP}done")
    expect("a1B2" not in text, f"the secret stays in: {text}")
    expect("done" in text, "the rest of the log is gone")


@pytest.mark.parametrize("place", [400, 1000, 4500])
def test_a_key_that_spans_the_cut_leaves_no_part(place: int) -> None:
    mark = "PRIVATE KEY-----"
    key = [f"-----BEGIN {mark}", *["Zq9" * 21] * 40, f"-----END {mark}"]
    lines = [f"line {number}" for number in range(place // 8)]
    rest = [f"after {number}" for number in range(900)]
    text = logs.excerpt("\n".join([*lines, *key, *rest]), limit=5000)
    expect("Zq9Zq9" not in text, "a part of the key stays in the log")
    expect("lines cut ...]" in text, "the log was not cut")


@pytest.mark.parametrize("after", [['password="' + "x" * 40] * 60, ["ghp_" + "a1B2" * 9] * 60])
def test_a_shrunken_log_leaves_no_part_of_a_key(after: list[str]) -> None:
    mark = "PRIVATE KEY-----"
    key = [f"-----BEGIN {mark}", *["Zq9" * 21] * 40, f"-----END {mark}"]
    lines = [f"line {number}" for number in range(400)]
    text = logs.excerpt("\n".join([*lines, *key, *after]), limit=2000)
    expect("Zq9Zq9" not in text, "a part of the key stays in the log")


SOUND = {"finding": report.SOUND, "reason": "one answer"}
ROWS = [
    case("counted", audit=SOUND),
    case("early", "2026-11-01", audit=SOUND),
    case("solved", audit=SOUND),
    case("unsure", audit={"finding": report.AMBIGUOUS, "reason": "two answers"}),
    case("raw"),
    case("open"),
    {"id": "gone", "status": "no-log"},
]
DIGESTS = {row["id"]: f"g-{row['id']}" for row in ROWS}
RUNS = [
    attempt("counted", grade.WRONG_CLASS),
    attempt("counted", grade.CORRECT, attempt=2),
    attempt("counted", grade.BLIND_RETRY, model="claude-haiku-5-5"),
    attempt("early", grade.WRONG_TARGET),
    attempt("solved", grade.CORRECT),
    attempt("unsure", grade.WRONG_CLASS),
    attempt("raw", grade.WRONG_CLASS),
    attempt("open", grade.NO_RESULT),
    attempt("open", grade.WRONG_CLASS, grader="older"),
]


def test_a_case_counts_after_a_miss_and_a_sound_audit() -> None:
    summary = report.summarize(ROWS, DIGESTS, RUNS)
    expect_equal(
        summary["standing"],
        {"counted": 2, "retired": 1, "ambiguous": 1, "unaudited": 1, "open": 1},
    )
    expect_equal(summary["counted_by_split"], {corpus.HELDOUT: 1, corpus.DERIVE: 1})
    expect_equal(summary["screened_out"], {"no-log": 1})
    expect_equal((summary["no_result"], summary["old_grader_runs"]), (1, 1))
    expect_equal(summary["cost_usd"], 4.5)
    expect_equal(summary["tokens"], {"input_tokens": 700, "output_tokens": 70})


def test_the_headline_is_the_held_out_score_of_each_attempt() -> None:
    headline = report.summarize(ROWS, DIGESTS, RUNS)["headline_heldout_counted"]
    passed = {name: (rate["passed"], rate["attempts"]) for name, rate in headline.items()}
    expect_equal(
        passed,
        {
            "claude-haiku-5-5 attempt 1": (0, 1),
            "claude-opus-5-6 attempt 1": (0, 1),
            "claude-opus-5-6 attempt 2": (1, 1),
        },
    )


def test_no_attempt_has_no_rate() -> None:
    expect_equal(report.rate([])["pass_rate"], None)


def test_the_report_checks_the_committed_summary(tmp_path: Path) -> None:
    rows = [case("a", audit=SOUND)]
    digest = grade.case_digest(rows[0], "boom\n")
    suite = suite_of(tmp_path, rows, [attempt("a", grade.WRONG_CLASS, grader=digest)])
    argv = ["--suite", str(suite), "report"]
    expect_equal(cli.main([*argv, "--check"]), cli.EXIT_DRIFT)
    expect_equal(cli.main(argv), cli.EXIT_OK)
    expect_equal(json.loads((suite / cli.SUMMARY).read_text(encoding="utf-8"))["counted"], 1)
    expect_equal(cli.main([*argv, "--check"]), cli.EXIT_OK)


def test_a_missing_log_is_a_config_error(tmp_path: Path) -> None:
    suite = suite_of(tmp_path, [case("a")], [])
    (suite / corpus.LOGS / "a.log").rename(tmp_path / "moved.log")
    expect_equal(cli.main(["--suite", str(suite), "report"]), cli.EXIT_CONFIG)
