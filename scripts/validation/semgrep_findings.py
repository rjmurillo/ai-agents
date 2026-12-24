"""Severity policy for local Semgrep scans."""

from __future__ import annotations

from typing import TypeAlias

ADVISORY_SEVERITIES = frozenset({"WARNING", "MEDIUM", "INFO", "LOW", "INVENTORY", "EXPERIMENT"})
_JsonValue: TypeAlias = "str | int | float | bool | list[_JsonValue] | dict[str, _JsonValue] | None"


def findings_are_advisory(report: dict[str, _JsonValue]) -> bool:
    """Check every finding's severity in a verified report.

    Returns:
        True if the report contains findings and all are known advisories.
    """
    findings = report.get("results")
    return isinstance(findings, list) and bool(findings) and all(map(_is_advisory, findings))


def _is_advisory(finding: _JsonValue) -> bool:
    extra = finding.get("extra") if isinstance(finding, dict) else None
    severity = extra.get("severity") if isinstance(extra, dict) else None
    return isinstance(severity, str) and severity in ADVISORY_SEVERITIES
