"""Severity policy for local Semgrep scans."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from scripts.validation.semgrep_constant_sql import constant_sql_location

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.validation.semgrep_constant_sql import JsonValue

ADVISORY_SEVERITIES = frozenset({"WARNING", "MEDIUM", "INFO", "LOW", "INVENTORY", "EXPERIMENT"})


def findings_are_nonblocking(report: dict[str, JsonValue], base_dir: Path) -> bool:
    """Check every finding in a verified report. Relative paths resolve from ``base_dir``.

    A report that passes prints a note for each finding cleared as constant SQL.

    Returns:
        True if the report contains findings and each is a known advisory or
        holds SQL that the source proves constant.
    """
    results = report.get("results")
    findings = results if isinstance(results, list) else []
    cleared = [
        constant_sql_location(finding, base_dir)
        for finding in findings
        if not _is_advisory(finding)
    ]
    nonblocking = bool(findings) and None not in cleared
    if nonblocking:
        sys.stderr.writelines(
            f"NOTE: {location}: cleared, the file proves this SQL constant\n"
            for location in cleared
        )
    return nonblocking


def _is_advisory(finding: JsonValue) -> bool:
    extra = finding.get("extra") if isinstance(finding, dict) else None
    severity = extra.get("severity") if isinstance(extra, dict) else None
    return isinstance(severity, str) and severity in ADVISORY_SEVERITIES
