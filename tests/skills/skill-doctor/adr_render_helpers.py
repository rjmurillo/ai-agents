"""Scan files, report.json bodies and a report runner for the adr_drift render tests."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from render_report import main

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    import pytest

SCAN = "adr_drift/my-repo.json"


def finding(**overrides: Any) -> dict[str, Any]:
    base = {
        "id": "abc123def456",
        "kind": "adr-duplicate-number",
        "group": "Numbering",
        "severity": "high",
        "confidence": "deterministic",
        "evidence": {"path": "docs/adr/ADR-001-b.md", "line": 3},
        "suggested_fix": "Rename the later file to 124.",
    }
    return {**base, **overrides}


def resolved(findings: list[dict[str, Any]], **repo_extra: Any) -> dict[str, Any]:
    repo = {
        "repo": "my-repo",
        "head": "abc",
        "examined": 300,
        "commit_limit_reached": False,
        "findings": findings,
        **repo_extra,
    }
    return {"repos": [repo]}


def write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def scan_file(root: Path, findings: Sequence[dict[str, Any] | None], **extra: Any) -> None:
    scan = {"repo": "/r", "head": "abc", "examined": 300, "truncated": False, **extra}
    write(root / SCAN, {**scan, "findings": list(findings)})


def section(**entry: Any) -> dict[str, Any]:
    return {"repos": [{"repo": "my-repo", "scan": SCAN, **entry}]}


def run(
    root: Path, report: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> tuple[int, str, str]:
    write(root / "report.json", report)
    code = 0
    try:
        main([str(root / "report.json")])
    except SystemExit as exc:
        code = int(exc.code or 0)
    err = capsys.readouterr().err
    html = root / "report.html"
    return code, html.read_text(encoding="utf-8") if html.is_file() else "", err


def adr_only(**entry: Any) -> dict[str, Any]:
    return {"mode": "adr_only", "adr_drift": entry or section()}
