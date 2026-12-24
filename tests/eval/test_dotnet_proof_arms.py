"""Tests for scripts/dotnet_proof/arms.py.

The .NET SDK is faked, except in the binding tests, which skip without the pinned SDK.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scripts.dotnet_proof import arms
from scripts.dotnet_proof.arms import CorpusError, ProofArm, ToolError
from tests.eval.dotnet_proof_support import CASES, DOC, MARKED, fake_run, fake_sdk, row, scanner
from tests.lib.expectations import expect, expect_equal


def test_csharp_fences_keeps_only_csharp_and_its_opening_line() -> None:
    expect_equal(arms.csharp_fences(DOC), {2: "using System;\nMath.Abs(1);"})


def test_csharp_fences_runs_an_unclosed_fence_to_the_end_like_the_scanner() -> None:
    expect_equal(arms.csharp_fences("```cs\nMath.Abs(1);\n"), {1: "Math.Abs(1);\n"})
    expect_equal(arms.csharp_fences("```python\nx\n"), {})


def test_edit_fence_changes_one_name_and_no_line_number() -> None:
    edited = arms.edit_fence(DOC, CASES["pairs"][0])
    expect_equal(arms.csharp_fences(edited), {2: "using System;\nMath.Absolute(1);"})
    expect_equal(len(edited.splitlines()), len(DOC.splitlines()))


@pytest.mark.parametrize(("fence", "find"), [(2, "Math.Sqrt"), (99, "Math.Abs")])
def test_edit_fence_refuses_a_case_that_no_longer_matches(fence: int, find: str) -> None:
    case = {"id": "pair-01", "doc": "d.md", "fence": fence, "find": find, "replace": "x"}
    with pytest.raises(CorpusError, match=rf"pair-01: fence {fence} of d\.md"):
        arms.edit_fence(DOC, case)


def test_unproven_names_reports_missing_members_and_unknown_types_only() -> None:
    rows = [
        row("Absolute", "missing"),
        row("SqlException", "unresolved"),
        row("Order", "unresolved"),
        row("status", "unresolved"),
        row("Message", "dependent"),
        row("Math", "proven"),
    ]
    expect_equal(arms.unproven_names(rows, {"Order"}), {"Absolute", "SqlException"})


def test_a_missing_member_stays_a_finding_when_the_document_declares_that_name() -> None:
    expect_equal(arms.unproven_names([row("Order", "missing")], {"Order"}), {"Order"})


def test_scanner_arm_honors_markers_only_when_asked() -> None:
    expect_equal(scanner(honor_markers=True)({"d.md": MARKED}), {})
    expect_equal(scanner(honor_markers=False)({"d.md": MARKED}), {"d.md#L2": {"Widget"}})


@pytest.mark.parametrize("path", ["../escape.md", "/escape.md"])
def test_scanner_arm_refuses_a_document_outside_the_scan_folder(path: str) -> None:
    with pytest.raises(CorpusError, match="leaves the scan folder"):
        scanner(honor_markers=False)({path: DOC})


def test_tree_digest_changes_with_content_and_with_a_name(tmp_path: Path) -> None:
    (tmp_path / "a.dll").write_bytes(b"1")
    first = arms.tree_digest(tmp_path)
    (tmp_path / "a.dll").write_bytes(b"2")
    second = arms.tree_digest(tmp_path)
    (tmp_path / "a.dll").rename(tmp_path / "b.dll")
    expect_equal(len({first, second, arms.tree_digest(tmp_path)}), 3)


def test_proof_arm_binds_with_pinned_inputs_and_records_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = tmp_path / "build"
    build.mkdir()
    rows = [row("Absolute", "missing"), row("Math", "proven")]
    calls = fake_run(monkeypatch, lambda fences: json.dumps({key: [*rows] for key in fences}))
    arm = ProofArm(fake_sdk(tmp_path / "sdk"), build)
    expect_equal(arm({"d.md": DOC}, ("System",)), {"d.md#L2": {"Absolute"}})
    expect_equal(arm.cost["peak_rss_kib"], 2048)
    expect_equal(
        set(arm.tool_digests),
        {
            "dotnet",
            "csc.dll",
            "Microsoft.CodeAnalysis.dll",
            "Microsoft.CodeAnalysis.CSharp.dll",
            "reference_pack",
        },
    )
    expect_equal(calls[-1][-1], "System")
    expect(arms.PACK_VERSION in calls[-1][-3], "the pinned pack is not the reference directory")


@pytest.mark.parametrize(
    ("output", "problem"), [("{}", "incomplete"), ("[]", "incomplete"), ("{", "unreadable")]
)
def test_proof_arm_refuses_partial_or_malformed_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: str, problem: str
) -> None:
    fake_run(monkeypatch, lambda _: output)
    arm = ProofArm(fake_sdk(tmp_path), tmp_path)
    with pytest.raises(ToolError, match=problem):
        arm({"d.md": DOC})


@pytest.fixture(scope="module")
def real_arm(tmp_path_factory: pytest.TempPathFactory) -> ProofArm:
    if sys.platform != "linux" or not Path("/usr/bin/time").exists():
        pytest.skip("the adapter needs GNU time and timeout")
    try:
        return ProofArm(Path.home() / ".dotnet", tmp_path_factory.mktemp("adapter"))
    except arms.MissingInputError as exc:
        pytest.skip(f"the pinned .NET SDK is absent: {exc}")


@pytest.mark.parametrize(
    ("code", "name", "kind"),
    [
        ("System.Math.Abs(1);", "Abs", "proven"),
        ("System.Math.Absolute(1);", "Absolute", "missing"),
        ("var n = 1; System.Math.Abs(n);", "n", "local"),
        ("_ = nameof(System.Math.Abs);", "Abs", "proven"),
        ("_ = nameof(System.Math.Absolute);", "Absolute", "missing"),
        ("new Widget().Spin();", "Widget", "unresolved"),
        ("new Widget().Spin();", "Spin", "dependent"),
        ('string? s = "a"; _ = s?.Trim()?.Length;', "Length", "proven"),
        ('string? s = "a"; _ = s?.Trim()?.Size;', "Size", "missing"),
        ('string? s = "a"; _ = s?.Trimmed()?.Length;', "Trimmed", "missing"),
        ("System.Math.Abs(value: 1);", "value", "proven"),
        ("System.Math.Abs(number: 1);", "number", "missing"),
        ("Widget.Spin(speed: 1);", "speed", "dependent"),
        ('_ = "a" is { Length: 1 };', "Length", "proven"),
        ('_ = "a" is { Size: 1 };', "Size", "missing"),
        ("[System.Obsolete(DiagnosticId = null)] class C { }", "DiagnosticId", "proven"),
        ("[System.Obsolete(Reason = null)] class C { }", "Reason", "missing"),
    ],
)
def test_the_real_adapter_judges_each_kind_of_name(
    real_arm: ProofArm, code: str, name: str, kind: str
) -> None:
    rows = real_arm.bind({"f": code})["f"]
    expect_equal([found["kind"] for found in rows if found["name"] == name], [kind])


def test_the_real_adapter_skips_a_name_that_only_introduces_something(real_arm: ProofArm) -> None:
    code = "using Text = System.String; _ = new { Size = 1 }; _ = (left: 1, right: 2);"
    names = {found["name"] for found in real_arm.bind({"f": code})["f"]}
    expect_equal(names & {"Text", "Size", "left", "right"}, set())


def test_csharp_fences_match_the_fences_the_scanner_reads() -> None:
    marks = ("csharp", "cs", "C#", "CSharp", "python", "")
    text = "".join(f"```{mark}\nnew Widget();\n```\n" for mark in marks) + "```cs\nnew Widget();"
    found = scanner(honor_markers=False)({"d.md": text})
    expect_equal(set(found), set(arms.all_fences({"d.md": text})))
    expect_equal(len(found), 5)


def test_proof_arm_names_the_time_limit_when_the_adapter_is_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_run(monkeypatch, lambda _: "{}")
    arm = ProofArm(fake_sdk(tmp_path), tmp_path)
    monkeypatch.setattr(arms, "run_process", lambda *_, **__: (124, "", "", "exit code 124"))
    with pytest.raises(ToolError, match=r"limit 100 s\): exit code 124"):
        arm({"d.md": DOC})


def test_scanner_arm_refuses_a_scan_that_did_not_run() -> None:
    with pytest.raises(CorpusError, match=r"did not run.*: .*symbol"):
        arms.ScannerArm([], honor_markers=False)({"d.md": DOC})


def test_proof_arm_refuses_a_missing_pin(tmp_path: Path) -> None:
    with pytest.raises(ToolError, match="missing pinned input"):
        ProofArm(tmp_path, tmp_path)


def test_run_tool_reports_a_failed_tool() -> None:
    with pytest.raises(ToolError, match="exit code 3: why"):
        arms.run_tool([sys.executable, "-c", "import sys; print('why'); sys.exit(3)"])
    with pytest.raises(ToolError, match="not on PATH"):
        arms.run_tool(["/nonexistent/tool"])
    with pytest.raises(ToolError, match="Adapter: exit code 3"):
        arms.run_tool([sys.executable, "-c", "raise SystemExit(3)"], "Adapter")


def test_run_tool_hides_the_callers_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_DIR", "/elsewhere")
    seen = arms.run_tool([sys.executable, "-c", "import os; print('GIT_DIR' in os.environ)"])
    expect_equal(seen.strip(), "False")


def test_read_blob_refuses_anything_but_an_object_id() -> None:
    with pytest.raises(CorpusError):
        arms.read_blob("--batch")
    with pytest.raises(CorpusError):
        arms.read_blob("0" * 40 + "\n")
    with pytest.raises(ToolError):
        arms.read_blob("0" * 40)
