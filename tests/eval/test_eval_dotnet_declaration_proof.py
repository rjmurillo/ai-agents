"""Tests for scripts/eval/eval_dotnet_declaration_proof.py. The .NET SDK is faked."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "eval"))

import _dotnet_proof_arms as arms  # noqa: E402
import eval_dotnet_declaration_proof as proof  # noqa: E402

DOC = "a\n```csharp\nusing System;\nMath.Abs(1);\n```\n```python\nx\n```\n"


def row(name: str, kind: str) -> dict[str, Any]:
    return {"name": name, "kind": kind, "line": 1, "symbol": None}


def test_csharp_fences_keeps_only_csharp_and_its_opening_line() -> None:
    assert arms.csharp_fences(DOC) == {2: "using System;\nMath.Abs(1);"}


def test_csharp_fences_ignores_an_unclosed_fence() -> None:
    assert arms.csharp_fences("```cs\nMath.Abs(1);\n") == {}


def test_edit_fence_changes_one_name_and_no_line_number() -> None:
    edited = proof.edit_fence(DOC, 2, "Math.Abs", "Math.Absolute")
    assert arms.csharp_fences(edited) == {2: "using System;\nMath.Absolute(1);"}
    assert len(edited.splitlines()) == len(DOC.splitlines())


@pytest.mark.parametrize(("fence", "find"), [(2, "Math.Sqrt"), (99, "Math.Abs")])
def test_edit_fence_refuses_a_case_that_no_longer_matches(fence: int, find: str) -> None:
    with pytest.raises(proof.CorpusError):
        proof.edit_fence(DOC, fence, find, "x")


def test_unproven_names_reports_missing_members_and_unknown_types_only() -> None:
    rows = [
        row("Absolute", "missing"),
        row("SqlException", "unresolved"),
        row("Order", "unresolved"),
        row("status", "unresolved"),
        row("Message", "dependent"),
        row("Math", "proven"),
    ]
    assert arms.unproven_names(rows, {"Order"}) == {"Absolute", "SqlException"}


def test_a_missing_member_stays_a_finding_when_the_document_declares_that_name() -> None:
    assert arms.unproven_names([row("Order", "missing")], {"Order"}) == {"Order"}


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
        assert set(docs) == {"d.md", "pair-01/d.md", "drift-01/d.md"}
        return {
            "d.md#L2": {"Xunit"},
            "pair-01/d.md#L2": {"Absolute"},
            "drift-01/d.md#L2": {"Ledger"},
        }

    counts = proof.tally(proof.score_cases(judge, {"d.md": DOC}, CASES), "dev")
    assert counts["correct"] == [4, 4]
    assert counts["caught"] == counts["preserved"] == [1, 1]


def test_score_cases_penalizes_silence_and_noise() -> None:
    silent = proof.tally(proof.score_cases(lambda _: {}, {"d.md": DOC}, CASES), "dev")
    assert silent["caught"] == silent["drift"] == silent["packages"] == [0, 1]
    assert silent["preserved"] == [1, 1]
    noisy = proof.score_cases(lambda d: {f"{k}#L2": {"Abs"} for k in d}, {"d.md": DOC}, CASES)
    assert proof.tally(noisy, "dev")["preserved"] == [0, 1]
    assert proof.tally(noisy, "heldout") == {"correct": [0, 0]}


def test_dump_rows_keeps_the_data_and_one_record_per_line() -> None:
    value = {"a": [{"x": 1, "y": "z"}, {"x": 2, "y": "w"}], "b": {}, "c": [1, 2], "d": [[], [3]]}
    text = proof.dump_rows(value)
    assert json.loads(text) == value
    assert '    {"x": 1, "y": "z"},\n' in text


def test_count_payoff_groups_causes_and_counts_inventions() -> None:
    names = {"a:1": {"Fact", "Order"}, "b:1": {"Absolute"}}
    labels = {"Fact": "package: xUnit", "Order": "example", "Absolute": proof.INVENTED}
    assert proof.count_payoff(names, labels) == {
        "causes": {"package": 1, "example": 1, proof.INVENTED: 1},
        "invented": 1,
    }


def test_count_payoff_refuses_a_name_nobody_explained() -> None:
    with pytest.raises(proof.CorpusError, match="Mystery"):
        proof.count_payoff({"a:1": {"Mystery"}}, {})


def report(**changes: Any) -> dict[str, Any]:
    held = {"caught": [18, 18], "preserved": [18, 18], "drift": [3, 3], "packages": [4, 4]}
    held.update(changes.get("heldout", {}))
    return {
        "arms": {
            "proof": {"heldout": held, "canonical_findings": changes.get("left", 10)},
            "unmarked": {"canonical_findings": 20},
        },
        "proof_cost": {"wall_seconds": 10.0, "peak_rss_kib": proof.MAX_RSS_KIB},
        "payoff": {"canonical": {"invented": changes.get("invented", 1)}},
    }


def test_check_targets_passes_at_every_boundary() -> None:
    assert all(proof.check_targets(report()).values())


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
def test_check_targets_fails_the_one_target_that_missed(
    changes: dict[str, Any], target: str
) -> None:
    results = proof.check_targets(report(**changes))
    assert [name for name, met in results.items() if not met] == [target]


SYMBOLS = [
    {
        "name": "run_scan",
        "kind": "function",
        "file": "scan.py",
        "line": 1,
        "signature": "def run_scan():",
        "documented": True,
    }
]


def scanner(*, honor_markers: bool) -> proof.ScannerArm:
    source = proof.doc_accuracy.SourceSymbol
    known = {k: v for k, v in SYMBOLS[0].items() if k in source.__init__.__code__.co_varnames}
    return proof.ScannerArm([source(**known).to_dict()], honor_markers=honor_markers)


MARKED = "<!-- doc-accuracy: external-sdk dotnet -- .NET examples -->\n" + (
    "```csharp\nvar x = new Widget();\n```\n"
)


def test_scanner_arm_honors_markers_only_when_asked() -> None:
    assert scanner(honor_markers=True)({"d.md": MARKED}) == {}
    assert scanner(honor_markers=False)({"d.md": MARKED}) == {"d.md#L2": {"Widget"}}


def test_audit_markers_counts_what_a_removed_marker_would_expose() -> None:
    docs = {"d.md": MARKED, "plain.md": DOC}
    arm = scanner(honor_markers=False)
    audit = proof.audit_markers(docs, arm, {})
    assert audit == {
        "d.md": {
            "sdk": "dotnet",
            "scanner_csharp": 1,
            "proof_csharp": 0,
            "other_languages": 0,
            "retirable": True,
        }
    }
    assert not proof.audit_markers(docs, arm, {"d.md#L2": {"Widget"}})["d.md"]["retirable"]


@pytest.mark.parametrize("path", ["../escape.md", "/tmp/escape.md"])
def test_scanner_arm_refuses_a_document_outside_the_scan_folder(path: str) -> None:
    with pytest.raises(proof.CorpusError, match="leaves the scan folder"):
        scanner(honor_markers=False)({path: DOC})


def test_tree_digest_changes_with_content_and_with_a_name(tmp_path: Path) -> None:
    (tmp_path / "a.dll").write_bytes(b"1")
    first = arms.tree_digest(tmp_path)
    (tmp_path / "a.dll").write_bytes(b"2")
    second = arms.tree_digest(tmp_path)
    (tmp_path / "a.dll").rename(tmp_path / "b.dll")
    assert len({first, second, arms.tree_digest(tmp_path)}) == 3


def fake_sdk(root: Path) -> Path:
    roslyn = root / "sdk" / arms.SDK_VERSION / "Roslyn" / "bincore"
    pack = root / "packs" / "Microsoft.NETCore.App.Ref" / arms.PACK_VERSION / "ref" / "net10.0"
    for folder in (roslyn, pack):
        folder.mkdir(parents=True)
    for name in ("csc.dll", "Microsoft.CodeAnalysis.dll", "Microsoft.CodeAnalysis.CSharp.dll"):
        (roslyn / name).write_bytes(b"dll")
    (root / "dotnet").write_text("", encoding="utf-8")
    return root


def fake_run(monkeypatch: pytest.MonkeyPatch, reply: Any) -> list[list[str]]:
    """Answer the adapter call with ``reply`` and record every command."""
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        if command[0].endswith("time"):
            Path(command[4]).write_text("2048\n", encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, reply(json.loads(kwargs["input"])), "")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(arms.subprocess, "run", run)
    return calls


def test_proof_arm_binds_with_pinned_inputs_and_records_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = tmp_path / "build"
    build.mkdir()
    rows = [row("Absolute", "missing"), row("Math", "proven")]
    calls = fake_run(monkeypatch, lambda fences: json.dumps(dict.fromkeys(fences, rows)))
    arm = proof.ProofArm(fake_sdk(tmp_path / "sdk"), build)
    assert arm({"d.md": DOC}, ("System",)) == {"d.md#L2": {"Absolute"}}
    assert arm.cost["peak_rss_kib"] == 2048
    assert set(arm.tool_digests) == {
        "csc.dll",
        "Microsoft.CodeAnalysis.CSharp.dll",
        "reference_pack",
    }
    assert calls[-1][-1] == "System"
    assert arms.PACK_VERSION in calls[-1][-2]


def test_proof_arm_refuses_partial_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_run(monkeypatch, lambda _: "{}")
    arm = proof.ProofArm(fake_sdk(tmp_path), tmp_path)
    with pytest.raises(proof.ToolError, match="incomplete"):
        arm({"d.md": DOC})


def test_proof_arm_refuses_a_missing_pin(tmp_path: Path) -> None:
    with pytest.raises(proof.ToolError, match="missing pinned input"):
        proof.ProofArm(tmp_path, tmp_path)


def test_run_reports_a_failed_tool() -> None:
    with pytest.raises(proof.ToolError, match="exit 3"):
        proof.ProofArm._run([sys.executable, "-c", "raise SystemExit(3)"])
    with pytest.raises(proof.ToolError, match="did not finish"):
        proof.ProofArm._run(["/nonexistent/tool"])


def test_read_blob_refuses_anything_but_an_object_id() -> None:
    with pytest.raises(proof.CorpusError):
        proof.read_blob("--batch")
    with pytest.raises(proof.CorpusError):
        proof.read_blob("0" * 40 + "\n")
    with pytest.raises(proof.ToolError):
        proof.read_blob("0" * 40)


def trial(folder: Path) -> Path:
    corpus = {"corpus_commit": "c", "canonical": [{"path": "d.md", "blob": "b"}]}
    files: dict[str, Any] = {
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
    monkeypatch.setattr(proof, "read_blob", lambda _: DOC)
    symbols = {"source_symbols": scanner(honor_markers=False)._symbols}
    monkeypatch.setattr(proof.doc_accuracy, "run_assessment", lambda *_: symbols)
    output = tmp_path / "report.json"
    code = proof.main(
        ["--dotnet-root", str(fake_sdk(tmp_path / "sdk")), "--trial", str(trial(folder))]
        + ["--output", str(output)]
    )
    written = json.loads(output.read_text(encoding="utf-8"))
    assert code == 1
    assert written["targets"]["T1_invented_caught"]
    assert not written["targets"]["T7_invented_in_the_wild"]
    assert written["payoff"]["before_repairs"] == {"causes": {"package": 1}, "invented": 0}
    assert "payoff" in capsys.readouterr().out


def test_main_exits_2_on_a_bad_corpus_and_3_on_a_missing_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(proof.doc_accuracy, "run_assessment", lambda *_: {"source_symbols": []})
    monkeypatch.setattr(proof, "read_blob", lambda _: DOC)
    assert proof.main(["--trial", str(tmp_path)]) == 2
    arguments = ["--trial", str(trial(tmp_path)), "--dotnet-root", str(tmp_path / "none")]
    assert proof.main(arguments) == 3


def test_every_committed_case_names_a_document_in_the_frozen_corpus() -> None:
    cases = json.loads((proof.TRIAL / "cases.json").read_text(encoding="utf-8"))
    corpus = json.loads((proof.TRIAL / "corpus.json").read_text(encoding="utf-8"))
    documents = {row["path"] for row in corpus["canonical"]}
    assert [len(cases[name]) for name in ("pairs", "drift", "packages")] == [36, 6, 8]
    assert {case["doc"] for group in cases.values() for case in group} <= documents
