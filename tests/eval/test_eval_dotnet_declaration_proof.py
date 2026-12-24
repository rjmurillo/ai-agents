"""Tests for scripts/eval/eval_dotnet_declaration_proof.py. The .NET SDK is faked."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.eval import eval_dotnet_declaration_proof as proof
from tests.require_support import require, require_equal

if TYPE_CHECKING:
    from collections.abc import Callable

arms = proof.arms
Record = arms.Record
DOC = "a\n```csharp\nusing System;\nMath.Abs(1);\n```\n```python\nx\n```\n"


def row(name: str, kind: str) -> Record:
    return {"name": name, "kind": kind, "line": 1, "symbol": None}


def test_csharp_fences_keeps_only_csharp_and_its_opening_line() -> None:
    require_equal(arms.csharp_fences(DOC), {2: "using System;\nMath.Abs(1);"})


def test_csharp_fences_ignores_an_unclosed_fence() -> None:
    require_equal(arms.csharp_fences("```cs\nMath.Abs(1);\n"), {})


def test_edit_fence_changes_one_name_and_no_line_number() -> None:
    edited = arms.edit_fence(DOC, CASES["pairs"][0])
    require_equal(arms.csharp_fences(edited), {2: "using System;\nMath.Absolute(1);"})
    require_equal(len(edited.splitlines()), len(DOC.splitlines()))


@pytest.mark.parametrize(("fence", "find"), [(2, "Math.Sqrt"), (99, "Math.Abs")])
def test_edit_fence_refuses_a_case_that_no_longer_matches(fence: int, find: str) -> None:
    with pytest.raises(proof.CorpusError):
        arms.edit_fence(DOC, {"fence": fence, "find": find, "replace": "x"})


def test_unproven_names_reports_missing_members_and_unknown_types_only() -> None:
    rows = [
        row("Absolute", "missing"),
        row("SqlException", "unresolved"),
        row("Order", "unresolved"),
        row("status", "unresolved"),
        row("Message", "dependent"),
        row("Math", "proven"),
    ]
    require_equal(arms.unproven_names(rows, {"Order"}), {"Absolute", "SqlException"})


def test_a_missing_member_stays_a_finding_when_the_document_declares_that_name() -> None:
    require_equal(arms.unproven_names([row("Order", "missing")], {"Order"}), {"Order"})


CASES = {
    "pairs": [
        {
            "id": "pair-01",
            "split": "dev",
            "doc": "d.md",
            "fence": 2,
            "find": "Math.Abs",
            "replace": "Math.Absolute",
            "valid": "Abs",
            "invented": "Absolute",
        }
    ],
    "drift": [
        {
            "id": "drift-01",
            "split": "dev",
            "doc": "d.md",
            "fence": 2,
            "find": "Math.Abs",
            "replace": "Ledger.Abs",
            "name": "Ledger",
        }
    ],
    "packages": [{"id": "package-01", "split": "dev", "doc": "d.md", "fence": 2, "name": "Xunit"}],
}


def test_score_cases_rewards_a_judge_that_separates_the_names() -> None:
    def judge(docs: dict[str, str]) -> proof.Findings:
        require_equal(set(docs), {"d.md", "pair-01/d.md", "drift-01/d.md"})
        return {
            "d.md#L2": {"Xunit"},
            "pair-01/d.md#L2": {"Absolute"},
            "drift-01/d.md#L2": {"Ledger"},
        }

    counts = proof.tally(proof.score_cases(judge, {"d.md": DOC}, CASES), "dev")
    require_equal(counts["correct"], [4, 4])
    require_equal(counts["caught"], [1, 1])
    require_equal(counts["preserved"], [1, 1])


def test_score_cases_penalizes_silence_and_noise() -> None:
    silent = proof.tally(proof.score_cases(lambda _: {}, {"d.md": DOC}, CASES), "dev")
    require_equal(silent["caught"], [0, 1])
    require_equal(silent["drift"], [0, 1])
    require_equal(silent["packages"], [0, 1])
    require_equal(silent["preserved"], [1, 1])
    noisy = proof.score_cases(lambda d: {f"{k}#L2": {"Abs"} for k in d}, {"d.md": DOC}, CASES)
    require_equal(proof.tally(noisy, "dev")["preserved"], [0, 1])
    require_equal(proof.tally(noisy, "heldout"), {"correct": [0, 0]})


def test_dump_rows_keeps_the_data_and_one_record_per_line() -> None:
    value = {"a": [{"x": 1, "y": "z"}, {"x": 2, "y": "w"}], "b": {}, "c": [1, 2], "d": [[], [3]]}
    text = proof.dump_rows(value)
    require_equal(json.loads(text), value)
    require('    {"x": 1, "y": "z"},\n' in text)


def test_count_payoff_groups_causes_and_counts_inventions() -> None:
    names = {"a:1": {"Fact", "Order"}, "b:1": {"Absolute"}}
    labels = {"Fact": "package: xUnit", "Order": "example", "Absolute": proof.INVENTED}
    require_equal(
        proof.count_payoff(names, labels),
        {
            "causes": {"package": 1, "example": 1, proof.INVENTED: 1},
            "invented": 1,
        },
    )


def test_count_payoff_refuses_a_name_nobody_explained() -> None:
    with pytest.raises(proof.CorpusError, match="Mystery"):
        proof.count_payoff({"a:1": {"Mystery"}}, {})


def report(heldout: Record | None = None, left: int = 10, invented: int = 1) -> Record:
    full = {"caught": [18, 18], "preserved": [18, 18], "drift": [3, 3], "packages": [4, 4]}
    held = {**full, **(heldout or {})}
    return {
        "arms": {
            "proof": {"heldout": held, "canonical_findings": left},
            "unmarked": {"canonical_findings": 20},
        },
        "proof_cost": {"wall_seconds": 10.0, "peak_rss_kib": proof.MAX_RSS_KIB},
        "payoff": {"canonical": {"invented": invented}},
    }


def test_check_targets_passes_at_every_boundary() -> None:
    require(all(proof.check_targets(report()).values()))


@pytest.mark.parametrize(
    ("changes", "target"),
    [
        ({"heldout": {"caught": [16, 18]}}, "T1_invented_caught"),
        ({"heldout": {"preserved": [17, 18]}}, "T2_valid_preserved"),
        ({"heldout": {"packages": [3, 4]}}, "T3_drift_and_packages"),
        ({"left": 11}, "T4_findings_left"),
        ({"invented": 0}, "T7_invented_in_the_wild"),
    ],
)
def test_check_targets_fails_the_one_target_that_missed(changes: Record, target: str) -> None:
    results = proof.check_targets(report(**changes))
    require_equal([name for name, met in results.items() if not met], [target])


SYMBOLS = [
    {
        "name": "run_scan",
        "kind": "function",
        "file": "scan.py",
        "line": 1,
        "signature": "def run_scan():",
    }
]


def scanner(*, honor_markers: bool) -> arms.ScannerArm:
    return arms.ScannerArm(SYMBOLS, honor_markers=honor_markers)


MARKED = (
    "<!-- doc-accuracy: external-sdk dotnet -- .NET examples -->\n"
    "```csharp\nvar x = new Widget();\n```\n"
)


def test_scanner_arm_honors_markers_only_when_asked() -> None:
    require_equal(scanner(honor_markers=True)({"d.md": MARKED}), {})
    require_equal(scanner(honor_markers=False)({"d.md": MARKED}), {"d.md#L2": {"Widget"}})


def test_audit_markers_counts_what_a_removed_marker_would_expose() -> None:
    docs = {"d.md": MARKED, "plain.md": DOC}
    arm = scanner(honor_markers=False)
    labels = {"Widget": "package: Acme", "Order": "example"}
    audit = proof.audit_markers(docs, arm, {"d.md#L2": [row("Math", "proven")]}, labels)
    require_equal(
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
    require_equal((kept["package"], kept["example"], kept["retirable"]), (1, 1, False))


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
    require_equal(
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
    require_equal(proof.count(found), 2)
    require_equal(proof.count_occurrences(found, docs), 3)
    require_equal(proof.count_occurrences({}, docs), 0)


def test_measure_scanner_reports_index_time_inside_the_total(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: {"source_symbols": SYMBOLS})
    cost, returned = proof.measure_scanner({"d.md": DOC})
    require(returned is SYMBOLS)
    require(0 <= cost["index_seconds"] <= cost["wall_seconds"])
    require(cost["peak_rss_kib"] > 0)


@pytest.mark.parametrize("path", ["../escape.md", "/escape.md"])
def test_scanner_arm_refuses_a_document_outside_the_scan_folder(path: str) -> None:
    with pytest.raises(proof.CorpusError, match="leaves the scan folder"):
        scanner(honor_markers=False)({path: DOC})


def test_tree_digest_changes_with_content_and_with_a_name(tmp_path: Path) -> None:
    (tmp_path / "a.dll").write_bytes(b"1")
    first = arms.tree_digest(tmp_path)
    (tmp_path / "a.dll").write_bytes(b"2")
    second = arms.tree_digest(tmp_path)
    (tmp_path / "a.dll").rename(tmp_path / "b.dll")
    require_equal(len({first, second, arms.tree_digest(tmp_path)}), 3)


def fake_sdk(root: Path) -> Path:
    roslyn = root / "sdk" / arms.SDK_VERSION / "Roslyn" / "bincore"
    pack = root / "packs" / "Microsoft.NETCore.App.Ref" / arms.PACK_VERSION / "ref" / "net10.0"
    for folder in (roslyn, pack):
        folder.mkdir(parents=True)
    for name in ("csc.dll", "Microsoft.CodeAnalysis.dll", "Microsoft.CodeAnalysis.CSharp.dll"):
        (roslyn / name).write_bytes(b"dll")
    (root / "dotnet").write_text("", encoding="utf-8")
    return root


def fake_run(
    monkeypatch: pytest.MonkeyPatch, reply: Callable[[dict[str, str]], str]
) -> list[list[str]]:
    """Replace the process runner. The adapter call gets ``reply``, and every command is kept.

    Returns:
        The list that receives each command.
    """
    calls: list[list[str]] = []

    def run(
        command: list[str], _workdir: Path, _env: dict[str, str], **_options: float
    ) -> tuple[int, str, str, str]:
        calls.append(command)
        if not command[0].endswith("time"):
            return 0, "", "", ""
        Path(command[4]).write_text("2048\n", encoding="utf-8")
        fences = json.loads((Path(command[4]).parent / "fences.json").read_text(encoding="utf-8"))
        return 0, reply(fences), "", ""

    monkeypatch.setattr(arms, "run_process", run)
    return calls


def test_proof_arm_binds_with_pinned_inputs_and_records_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = tmp_path / "build"
    build.mkdir()
    rows = [row("Absolute", "missing"), row("Math", "proven")]
    calls = fake_run(monkeypatch, lambda fences: json.dumps({key: [*rows] for key in fences}))
    arm = proof.ProofArm(fake_sdk(tmp_path / "sdk"), build)
    require_equal(arm({"d.md": DOC}, ("System",)), {"d.md#L2": {"Absolute"}})
    require_equal(arm.cost["peak_rss_kib"], 2048)
    require_equal(
        set(arm.tool_digests),
        {
            "csc.dll",
            "Microsoft.CodeAnalysis.CSharp.dll",
            "reference_pack",
        },
    )
    require_equal(calls[-1][-1], "System")
    require(arms.PACK_VERSION in calls[-1][-3])


def test_proof_arm_refuses_partial_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_run(monkeypatch, lambda _: "{}")
    arm = proof.ProofArm(fake_sdk(tmp_path), tmp_path)
    with pytest.raises(proof.ToolError, match="incomplete"):
        arm({"d.md": DOC})


def test_proof_arm_refuses_a_missing_pin(tmp_path: Path) -> None:
    with pytest.raises(proof.ToolError, match="missing pinned input"):
        proof.ProofArm(tmp_path, tmp_path)


def test_run_tool_reports_a_failed_tool() -> None:
    with pytest.raises(proof.ToolError, match="exit code 3: why"):
        arms.run_tool([sys.executable, "-c", "import sys; print('why'); sys.exit(3)"])
    with pytest.raises(proof.ToolError, match="not on PATH"):
        arms.run_tool(["/nonexistent/tool"])


def test_read_blob_refuses_anything_but_an_object_id() -> None:
    with pytest.raises(proof.CorpusError):
        arms.read_blob("--batch")
    with pytest.raises(proof.CorpusError):
        arms.read_blob("0" * 40 + "\n")
    with pytest.raises(proof.ToolError):
        arms.read_blob("0" * 40)


def trial(folder: Path) -> Path:
    corpus = {"corpus_commit": "c", "canonical": [{"path": "d.md", "blob": "b"}]}
    files: Record = {
        "corpus": {**corpus, "generated": [{"path": "copy.md", "blob": "b"}]},
        "history": corpus,
        "cases": {
            name: [case, {**case, "id": f"{case['id']}-held", "split": "heldout"}]
            for name, (case,) in CASES.items()
        },
        "labels": {"Xunit": "package: xUnit"},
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
    require_equal(code, 1)
    require(written["targets"]["T1_invented_caught"])
    require(not written["targets"]["T7_invented_in_the_wild"])
    require_equal(written["payoff"]["before_repairs"], {"causes": {"package": 1}, "invented": 0})
    require("payoff" in capsys.readouterr().out)


def test_main_exits_2_on_a_bad_corpus_and_3_on_a_missing_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(arms.doc_accuracy, "run_assessment", lambda *_: {"source_symbols": []})
    monkeypatch.setattr(arms, "read_blob", lambda _: DOC)
    require_equal(proof.main(["--trial", str(tmp_path)]), 2)
    arguments = ["--trial", str(trial(tmp_path)), "--dotnet-root", str(tmp_path / "none")]
    require_equal(proof.main(arguments), 3)


def test_every_committed_case_names_a_document_in_the_frozen_corpus() -> None:
    cases = json.loads((arms.TRIAL / "cases.json").read_text(encoding="utf-8"))
    corpus = json.loads((arms.TRIAL / "corpus.json").read_text(encoding="utf-8"))
    documents = {row["path"] for row in corpus["canonical"]}
    require_equal([len(cases[name]) for name in ("pairs", "drift", "packages")], [36, 6, 8])
    require({case["doc"] for group in cases.values() for case in group} <= documents)
