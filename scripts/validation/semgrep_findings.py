"""Severity policy for local Semgrep scans."""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

from scripts.validation.semgrep_constant_sql import is_constant_sql_finding

ADVISORY_SEVERITIES = frozenset({"WARNING", "MEDIUM", "INFO", "LOW", "INVENTORY", "EXPERIMENT"})
_JsonValue: TypeAlias = "str | int | float | bool | list[_JsonValue] | dict[str, _JsonValue] | None"


def findings_are_nonblocking(report: dict[str, _JsonValue], base_dir: Path) -> bool:
    """Check every finding in a verified report. Relative paths resolve from ``base_dir``.

    Returns:
        True if the report contains findings and each is a known advisory or
        holds SQL that the source proves constant.
    """
    findings = report.get("results")
    return (
        isinstance(findings, list)
        and bool(findings)
        and all(
            _is_advisory(finding) or is_constant_sql_finding(finding, base_dir)
            for finding in findings
        )
    )


def _is_advisory(finding: _JsonValue) -> bool:
    extra = finding.get("extra") if isinstance(finding, dict) else None
    severity = extra.get("severity") if isinstance(extra, dict) else None
    return isinstance(severity, str) and severity in ADVISORY_SEVERITIES
