"""report_adr.py: what a finding row names, and a finding that is not an object."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from adr_render_helpers import adr_only, finding, run, scan_file

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_a_non_object_finding_exits_2_instead_of_reporting_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    findings: list[Any] = [None]
    scan_file(tmp_path, findings)

    code, html, err = run(tmp_path, adr_only(), capsys)

    expect_equal((code, html), (2, ""))
    expect("non-object finding" in err, err)


def test_history_findings_for_two_folders_name_their_own_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    findings = [
        finding(
            group="History",
            evidence={"sha": "c" * 40, "subject": "drop ADR-1", "adr": adr},
        )
        for adr in ("docs/adr/ADR-001-a.md", "other/adr/ADR-001-b.md")
    ]
    scan_file(tmp_path, findings)

    code, html, _ = run(tmp_path, adr_only(), capsys)

    expect_equal(code, 0)
    for path in ("docs/adr/ADR-001-a.md", "other/adr/ADR-001-b.md"):
        expect(path in html, f"the report names {path}")
