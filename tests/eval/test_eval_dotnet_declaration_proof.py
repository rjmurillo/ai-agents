"""Tests for scripts/eval/eval_dotnet_declaration_proof.py. The .NET SDK is faked."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.dotnet_proof import arms
from scripts.dotnet_proof.arms import CorpusError, Findings, Record
from scripts.eval import eval_dotnet_declaration_proof as proof
from tests.eval.dotnet_proof_support import (
    CASES,
    DOC,
    MARKED,
    SYMBOLS,
    fake_run,
    fake_sdk,
    needs_posix,
    row,
    scanner,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


def test_score_cases_rewards_a_judge_that_separates_the_names() -> None:
    def judge(docs: dict[str, str]) -> Findings:
        expect_equal(set(docs), {"d.md", "pair-01/d.md", "drift-01/d.md"})
        return {
            "d.md#L2": {"Xunit"},
            "pair-01/d.md#L2": {"Absolute"},
            "drift-01/d.md#L2": {"Ledger"},
        }

    counts = proof.tally(proof.score_cases(judge, {"d.md": DOC}, CASES), "dev")
    expect_equal(counts["correct"], [4, 4])
    expect_equal(counts["caught"], [1, 1])
    expect_equal(counts["preserved"], [1, 1])


def test_score_cases_penalizes_silence_and_noise() -> None:
    silent = proof.tally(proof.score_cases(lambda _: {}, {"d.md": DOC}, CASES), "dev")
    expect_equal(silent["caught"], [0, 1])
    expect_equal(silent["drift"], [0, 1])
    expect_equal(silent["packages"], [0, 1])
    expect_equal(silent["preserved"], [1, 1])
    noisy = proof.score_cases(lambda d: {f"{k}#L2": {"Abs"} for k in d}, {"d.md": DOC}, CASES)
    expect_equal(proof.tally(noisy, "dev")["preserved"], [0, 1])
    expect_equal(proof.tally(noisy, "heldout"), {"correct": [0, 0]})


def test_dump_rows_keeps_the_data_and_one_record_per_line() -> None:
    value: proof.Json = {
        "a": [{"x": 1, "y": "z"}, {"x": 2, "y": "w"}],
        "b": {},
        "c": [1, 2],
        "d": [[], [3]],
    }
    text = proof.dump_rows(value)
    expect_equal(json.loads(text), value)
    expect('    {"x": 1, "y": "z"},\n' in text, "a record spans lines")


PAYOFF_DOCS = {"d.md": DOC}


def test_count_payoff_groups_causes_and_counts_what_stayed_unjudged() -> None:
    names = {
        "d.md#L2": [
            row("Fact", "unresolved"),
            row("Absolute", "missing"),
            row("status", "unresolved"),
            row("Message", "dependent"),
        ]
    }
    labels = {"d.md#L2": {"Fact": "package: xUnit", "Absolute": proof.INVENTED}}
    expect_equal(
        proof.count_payoff(PAYOFF_DOCS, names, labels),
        {
            "causes": {proof.INVENTED: 1, "package": 1},
            "invented": 1,
            "kinds": {"dependent": 1, "missing": 1, "unresolved": 2},
            "dropped": 1,
            "findings": {"d.md#L2": ["Absolute", "Fact"]},
        },
    )


@pytest.mark.parametrize(
    "labels",
    [{}, {"other.md#L2": {"Mystery": "example"}}, {"d.md#L2": {"Mystery": "pakage: Typo"}}],
)
def test_require_causes_refuses_a_name_without_a_known_cause_in_that_fence(
    labels: proof.Labels,
) -> None:
    with pytest.raises(CorpusError, match=r"d\.md#L2 Mystery"):
        proof.require_causes({"canonical": {"d.md#L2": {"Mystery"}}}, {"canonical": labels})


def report(
    heldout: Record | None = None, left: int = 10, invented: int = 1, cost: Record | None = None
) -> Record:
    full = {"caught": [18, 18], "preserved": [18, 18], "drift": [3, 3], "packages": [4, 4]}
    held = {**full, **(heldout or {})}
    return {
        "arms": {
            "proof": {"heldout": held, "canonical_findings": left},
            "unmarked": {"canonical_findings": 20},
        },
        "proof_cost": {
            "wall_seconds": proof.MAX_WALL_SECONDS,
            "peak_rss_kib": proof.MAX_RSS_KIB,
            **(cost or {}),
        },
        "payoff": {"canonical": {"invented": invented}},
    }


def test_check_targets_passes_at_every_boundary() -> None:
    expect(all(proof.check_targets(report()).values()), "a boundary value missed its target")


@pytest.mark.parametrize(
    ("changes", "target"),
    [
        ({"heldout": {"caught": [16, 18]}}, "T1_invented_caught"),
        ({"heldout": {"preserved": [17, 18]}}, "T2_valid_preserved"),
        ({"heldout": {"packages": [3, 4]}}, "T3_drift_and_packages"),
        ({"left": 11}, "T4_findings_left"),
        ({"cost": {"wall_seconds": proof.MAX_WALL_SECONDS + 0.01}}, "T5_wall_seconds"),
        ({"cost": {"peak_rss_kib": proof.MAX_RSS_KIB + 1}}, "T6_peak_rss"),
        ({"invented": 0}, "T7_invented_in_the_wild"),
    ],
)
def test_check_targets_fails_the_one_target_that_missed(changes: Record, target: str) -> None:
    results = proof.check_targets(report(**changes))
    expect_equal([name for name, met in results.items() if not met], [target])


def test_audit_markers_counts_what_a_removed_marker_would_expose() -> None:
    docs = {"d.md": MARKED, "plain.md": DOC}
    arm = scanner(honor_markers=False)
    labels = {"d.md#L2": {"Widget": "package: Acme", "Order": "example"}}
    audit = proof.audit_markers(docs, arm, {"d.md#L2": [row("Math", "proven")]}, labels)
    expect_equal(
        audit,
        {
            "d.md": {
                "sdk": "dotnet",
                "scanner_csharp": 1,
                "proof_csharp": 0,
                "package": 0,
                "example": 0,
                "other_languages": 0,
                "framework_names": 1,
                "retirable": True,
            }
        },
    )
    names = {"d.md#L2": [row("Widget", "unresolved"), row("Order", "unresolved")]}
    kept = proof.audit_markers(docs, arm, names, labels)["d.md"]
    expect_equal((kept["package"], kept["example"], kept["retirable"]), (1, 1, False))


def marker_row(package: int, example: int, other: int, framework: int) -> Record:
    left = package + example
    return {
        "package": package,
        "example": example,
        "other_languages": other,
        "framework_names": framework,
        "proof_csharp": left,
        "retirable": left + other == 0,
    }


def test_summarize_markers_splits_the_kept_markers_by_cause() -> None:
    audit = {
        "clear": marker_row(0, 0, 0, 5),
        "mixed": marker_row(2, 1, 0, 5),
        "package": marker_row(2, 0, 3, 0),
        "example": marker_row(0, 1, 0, 5),
        "other": marker_row(0, 0, 2, 0),
    }
    expect_equal(
        proof.summarize_markers(audit),
        {
            "marked": 5,
            "retirable": 1,
            "package_names_left": 2,
            "mix_framework_and_package": 1,
            "only_example_names_left": 1,
            "only_other_languages_left": 1,
        },
    )


def test_count_occurrences_counts_whole_words_in_the_named_fence_only() -> None:
    docs = {"d.md": "Ledger\n```csharp\nLedger a = new Ledger();\nLedgers b;\n```\n"}
    found = {"d.md#L2": {"Ledger", "Ledgers"}}
    expect_equal(proof.count(found), 2)
    expect_equal(proof.count_occurrences(found, docs), 3)
    expect_equal(proof.count_occurrences({}, docs), 0)


@needs_posix
def test_measure_scanner_reports_index_time_inside_the_total(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: {"source_symbols": SYMBOLS})
    cost, returned = proof.measure_scanner({"d.md": DOC})
    expect(returned is SYMBOLS, "the index is not the one it built")
    expect(0 <= cost["index_seconds"] <= cost["wall_seconds"], "the index took longer than all")
    expect(cost["peak_rss_kib"] > 0, "no peak memory")


def trial(folder: Path) -> Path:
    corpus = {"corpus_commit": "c", "canonical": [{"path": "d.md", "blob": "b"}]}
    files: Record = {
        "corpus": {**corpus, "generated": [{"path": "copy.md", "blob": "b"}]},
        "history": corpus,
        "cases": {
            name: [case, {**case, "id": f"{case['id']}-held", "split": "heldout"}]
            for name, (case,) in CASES.items()
        },
        "labels": {
            name: {"d.md#L2": {"Xunit": "package: xUnit"}}
            for name in ("canonical", "before_repairs")
        },
    }
    for name, value in files.items():
        (folder / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
    return folder


def bind_like_roslyn(fences: dict[str, str]) -> str:
    names = {}
    for key, code in fences.items():
        rows = [row("Xunit", "unresolved")]
        rows += [row("Absolute", "missing")] if "Absolute" in code else []
        rows += [row("Ledger", "unresolved")] if "Ledger" in code else []
        names[key] = rows
    return json.dumps(names)


@needs_posix
def test_main_scores_a_whole_trial_and_reports_the_missed_payoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "trial"
    folder.mkdir()
    fake_run(monkeypatch, bind_like_roslyn)
    monkeypatch.setattr(arms, "read_blob", lambda _: DOC)
    symbols = {"source_symbols": SYMBOLS}
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: symbols)
    output = tmp_path / "report.json"
    code = proof.main(
        [
            *("--dotnet-root", str(fake_sdk(tmp_path / "sdk"))),
            *("--trial", str(trial(folder)), "--output", str(output)),
        ]
    )
    written = json.loads(output.read_text(encoding="utf-8"))
    expect_equal(code, 1)
    expect(written["targets"]["T1_invented_caught"], "T1 missed")
    expect(not written["targets"]["T7_invented_in_the_wild"], "T7 passed")
    expect_equal(written["payoff"]["before_repairs"]["causes"], {"package": 1})
    expect_equal(written["payoff"]["before_repairs"]["findings"], {"d.md#L2": ["Xunit"]})
    expect("payoff" in capsys.readouterr().out, "the summary is missing")


@needs_posix
def test_main_exits_2_on_a_bad_corpus_and_3_on_a_missing_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: {"source_symbols": SYMBOLS})
    monkeypatch.setattr(arms, "read_blob", lambda _: DOC)
    expect_equal(proof.main(["--trial", str(tmp_path)]), 2)
    arguments = ["--trial", str(trial(tmp_path)), "--dotnet-root", str(tmp_path / "none")]
    expect_equal(proof.main(arguments), 3)


@pytest.mark.parametrize(
    ("name", "content", "problem"),
    [("labels", "{", "labels.json is not JSON"), ("corpus", "[]", "TypeError")],
)
def test_main_exits_2_and_says_what_is_wrong_with_a_frozen_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, content: str, problem: str
) -> None:
    (trial(tmp_path) / f"{name}.json").write_text(content, encoding="utf-8")
    expect_equal(proof.main(["--trial", str(tmp_path)]), 2)
    expect(problem in capsys.readouterr().err, "the error does not say what is wrong")


def test_main_exits_3_when_git_hangs_inside_the_scanner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def hang(_root: Path, _files: list[str]) -> None:
        raise arms.doc_accuracy.subprocess.TimeoutExpired(["git"], 60)

    monkeypatch.setattr(arms, "read_blob", lambda _: DOC)
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", hang)
    expect_equal(proof.main(["--trial", str(trial(tmp_path))]), 3)


@needs_posix
def test_main_names_every_leftover_without_a_cause_in_one_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = trial(tmp_path)
    rows = [{"path": path, "blob": "b"} for path in ("a.md", "d.md")]
    corpus = {"corpus_commit": "c", "canonical": rows, "generated": rows}
    (folder / "corpus.json").write_text(json.dumps(corpus), encoding="utf-8")
    older = {"corpus_commit": "c", "canonical": [{"path": "old.md", "blob": "b"}]}
    (folder / "history.json").write_text(json.dumps(older), encoding="utf-8")
    (folder / "labels.json").write_text('{"canonical": {}, "before_repairs": {}}', encoding="utf-8")
    fake_run(monkeypatch, bind_like_roslyn)
    monkeypatch.setattr(arms, "read_blob", lambda _: MARKED)
    monkeypatch.setattr(proof, "score_cases", lambda *_: [])
    symbols = {"source_symbols": SYMBOLS}
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: symbols)
    code = proof.main(["--trial", str(folder), "--dotnet-root", str(fake_sdk(tmp_path / "sdk"))])
    error = capsys.readouterr().err
    expect_equal(code, 2)
    for name in ("canonical: a.md#L2", "canonical: d.md#L2", "before_repairs: old.md#L2"):
        expect(f"{name} Xunit" in error, error)


@needs_posix
def test_main_prints_the_result_and_exits_2_when_the_report_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_run(monkeypatch, bind_like_roslyn)
    monkeypatch.setattr(arms, "read_blob", lambda _: DOC)
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: {"source_symbols": SYMBOLS})
    code = proof.main(
        [
            *("--dotnet-root", str(fake_sdk(tmp_path / "sdk"))),
            *("--trial", str(trial(tmp_path)), "--output", str(tmp_path)),
        ]
    )
    expect_equal(code, 2)
    expect("targets" in capsys.readouterr().out, "the summary is missing")


def test_every_committed_case_names_a_document_in_the_frozen_corpus() -> None:
    cases = json.loads((arms.TRIAL / "cases.json").read_text(encoding="utf-8"))
    corpus = json.loads((arms.TRIAL / "corpus.json").read_text(encoding="utf-8"))
    documents = {row["path"] for row in corpus["canonical"]}
    expect_equal([len(cases[name]) for name in ("pairs", "drift", "packages")], [36, 6, 8])
    named = {case["doc"] for group in cases.values() for case in group}
    expect(named <= documents, "a case names a document outside the corpus")
