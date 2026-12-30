"""Tests for ``runs`` and ``check-text`` of scripts/friction_judge/corrections.py (issue #8207)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.friction_judge import corrections, typed_turns
from scripts.validation.check_correction_cases import digest
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.friction_judge.correction_records import (
        HostArms,
        HostCase,
        HostResult,
        HostRun,
        QuotableTurn,
        RunGrader,
    )

CONFIG_ERROR = 2


def _run(tmp_path: Path, name: str, *, passed: bool) -> HostRun:
    usage = {"inputTokens": 1, "outputTokens": 10, "cacheCreationInputTokens": 100}
    usage["cacheReadInputTokens"] = 9000
    trace = tmp_path / f"{name}.jsonl"
    record = {"type": "result", "modelUsage": {"m1": usage}}
    trace.write_text(json.dumps({"type": "system"}) + "\n" + json.dumps(record), encoding="utf-8")
    graders: list[RunGrader] = [{"name": "g1", "passed": passed}, {"name": "g2", "passed": True}]
    return {"passed": passed, "error": None, "tracePath": str(trace), "graders": graders}


def _result(tmp_path: Path, tag: str, day: str, with_run: HostRun | None = None) -> HostResult:
    arms: HostArms = {
        "with": [with_run or _run(tmp_path, f"{tag}w", passed=True)],
        "without": [_run(tmp_path, f"{tag}o", passed=False)],
    }
    case: HostCase = {"dir": "evals/asks", "arms": arms, "promptMarkdown": "Do it.", "graders": []}
    return {"partial": False, "startedAt": f"{day}T00:00:00Z", "cases": [case]}


def test_runs_pools_every_result_and_leaves_out_cache_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["runs", "--case", "asks"]
    for tag, day in (("a", "2026-12-28"), ("b", "2026-12-29")):
        path = tmp_path / f"{tag}.json"
        path.write_text(json.dumps(_result(tmp_path, tag, day)), encoding="utf-8")
        argv += ["--result", str(path)]
    expect_equal(corrections.main(argv), 0)
    expect_equal(
        json.loads(capsys.readouterr().out),
        {
            "with": {"passed": 2, "total": 2},
            "without": {"passed": 0, "total": 2},
            "graders": {"g1": {"with": 2, "without": 0}, "g2": {"with": 2, "without": 2}},
            "models": ["m1"],
            "date": "2026-12-29",
            "tokens": 444,
            "digest": digest("Do it.", []),
        },
    )


def test_runs_counts_the_last_report_of_a_session(tmp_path: Path) -> None:
    # A session can report twice. Usage is cumulative, and a crash report has none.
    run = _run(tmp_path, "w", passed=True)
    result = _result(tmp_path, "a", "2026-12-28", run)
    trace = Path(run["tracePath"] or "")
    usage = {"inputTokens": 5, "outputTokens": 50, "cacheCreationInputTokens": 500}
    later = [{"type": "result", "modelUsage": {"m1": usage}}, {"type": "result"}]
    text = "".join("\n" + json.dumps(record) for record in later)
    trace.write_text(trace.read_text("utf-8") + text, encoding="utf-8")
    expect_equal(corrections.count_runs([result], "asks")["tokens"], 555 + 111)


def test_runs_refuses_results_that_do_not_pool(tmp_path: Path) -> None:
    first = _result(tmp_path, "a", "2026-12-28")
    other = _result(tmp_path, "b", "2026-12-28")
    other["cases"][0]["promptMarkdown"] = "Do another task."
    for second, message in ((first, "counted twice"), (other, "different tasks or graders")):
        with pytest.raises(typed_turns.CorrectionsError, match=message) as caught:
            corrections.count_runs([first, second], "asks")
        expect_equal(caught.value.code, 1)


def test_runs_names_a_file_that_is_not_a_host_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "r.json"
    good = json.dumps(_result(tmp_path, "a", "2026-12-28"))
    null_prompt = good.replace('"Do it."', "null")
    expect(null_prompt != good, "the prompt must be replaced")
    for text in ("{}", "[]", null_prompt):
        path.write_text(text, encoding="utf-8")
        expect_equal(corrections.main(["runs", "--case", "asks", "--result", str(path)]), 1)
        expect("not a host result" in capsys.readouterr().err, "the error must name the wrong file")


def test_check_text_names_the_file_and_never_the_words(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    turn: QuotableTurn = {
        "id": "c1",
        "text": "one two three four five six",
        "before": ["a b c d e f g"],
    }
    (tmp_path / "corrections.json").write_text(json.dumps({"turns": [turn]}), encoding="utf-8")
    case = tmp_path / "case"
    (case / "graders").mkdir(parents=True)
    body = tmp_path / "body.md"
    body.write_text("My own words.", encoding="utf-8")
    argv = ["check-text", "--run-dir", str(tmp_path), str(case), str(body)]
    (case / "prompt.md").write_text("One two three four five.", encoding="utf-8")
    expect_equal(corrections.main(argv), 0)
    expect_equal(json.loads(capsys.readouterr().out), {"files": 2, "quotes": []})
    russian = "\u043d\u0435 \u0434\u0435\u043b\u0430\u0439 \u044d\u0442\u043e " * 2
    turn["before"].append(russian)
    (tmp_path / "corrections.json").write_text(json.dumps({"turns": [turn]}), encoding="utf-8")
    for text in ("say One, two three four five six", "x b c d e f g", russian):
        (case / "graders" / "g.md").write_text(text, encoding="utf-8")
        expect_equal(corrections.main(argv), 1)
        expect_equal(
            json.loads(capsys.readouterr().out)["quotes"], [f"{case}/graders/g.md: quotes c1"]
        )
    expect_equal(corrections.main([*argv, str(tmp_path / "missing.md")]), CONFIG_ERROR)
    body.write_text(turn["text"], encoding="utf-16")
    expect_equal(corrections.main(argv), CONFIG_ERROR)
    expect(f"{body}: not UTF-8" in capsys.readouterr().err, "the error must name the file")


@pytest.mark.parametrize("ascii_only", [True, False])
def test_check_text_reads_through_json_escapes(tmp_path: Path, *, ascii_only: bool) -> None:
    said = 'please don\u2019t stop\nthe whole batch "early" again'
    turns = {"turns": [{"id": "c1", "text": said, "before": []}]}
    (tmp_path / "corrections.json").write_text(json.dumps(turns), encoding="utf-8")
    public = tmp_path / "controls.json"
    public.write_text(json.dumps({"bad": [said]}, ensure_ascii=ascii_only), encoding="utf-8")
    expect_equal(corrections.quoted_in(tmp_path, [public])["quotes"], [f"{public}: quotes c1"])


def test_runs_refuses_a_result_that_would_give_a_wrong_count(tmp_path: Path) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_text('{"type": "system"}\n', encoding="utf-8")
    good = _result(tmp_path, "a", "2026-12-28")
    failed: HostRun = {**_run(tmp_path, "x", passed=False), "error": "timeout"}
    no_trace: HostRun = {**_run(tmp_path, "z", passed=True), "tracePath": None}
    untraced: HostRun = {**_run(tmp_path, "y", passed=True), "tracePath": str(empty)}
    partial: HostResult = {**good, "partial": True}
    no_case: HostResult = {**good, "cases": []}
    for bad, message in (
        (partial, "partial"),
        (no_case, "does not hold the case"),
        (_result(tmp_path, "b", "2026-12-28", failed), "did not finish: timeout"),
        (_result(tmp_path, "d", "2026-12-28", no_trace), "with --keep-temp"),
        (_result(tmp_path, "c", "2026-12-28", untraced), "no usage"),
    ):
        with pytest.raises(typed_turns.CorrectionsError, match=message) as caught:
            corrections.count_runs([bad], "asks")
        expect_equal(caught.value.code, 1)
