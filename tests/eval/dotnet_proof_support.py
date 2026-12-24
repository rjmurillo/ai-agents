"""Samples and a faked .NET SDK for the ADR-124 trial tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.dotnet_proof import arms
from scripts.dotnet_proof.arms import Record, ScannerArm

if TYPE_CHECKING:
    from collections.abc import Callable


needs_posix = pytest.mark.skipif(sys.platform == "win32", reason="the trial needs POSIX")


DOC = "a\n```csharp\nusing System;\nMath.Abs(1);\n```\n```python\nx\n```\n"


def row(name: str, kind: str) -> Record:
    return {"name": name, "kind": kind, "line": 1, "symbol": None}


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


SYMBOLS = [
    {
        "name": "run_scan",
        "kind": "function",
        "file": "scan.py",
        "line": 1,
        "signature": "def run_scan():",
    }
]


def scanner(*, honor_markers: bool) -> ScannerArm:
    return ScannerArm(SYMBOLS, honor_markers=honor_markers)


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
        if command[0] != "timeout":
            return 0, "", "", ""
        peak = Path(command[command.index("-o") + 1])
        peak.write_text("2048\n", encoding="utf-8")
        fences = json.loads((peak.parent / "fences.json").read_text(encoding="utf-8"))
        return 0, reply(fences), "", ""

    monkeypatch.setattr(arms, "run_process", run)
    return calls


MARKED = (
    "<!-- doc-accuracy: external-sdk dotnet -- .NET examples -->\n"
    "```csharp\nvar x = new Widget();\n```\n"
)
