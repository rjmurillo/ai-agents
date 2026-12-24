"""Severity policy for local Semgrep scans."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from scripts.validation.semgrep_constant_sql import is_constant_sql_finding

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.validation.semgrep_constant_sql import JsonValue

ADVISORY_SEVERITIES = frozenset({"WARNING", "MEDIUM", "INFO", "LOW", "INVENTORY", "EXPERIMENT"})


def findings_are_nonblocking(report: dict[str, JsonValue], base_dir: Path) -> bool:
    """Check every finding in a verified report. Relative paths resolve from ``base_dir``.

    Returns:
        True if the report contains findings and each is a known advisory or
        holds SQL that the source proves constant.
    """
    findings = report.get("results")
    return (
        isinstance(findings, list)
        and bool(findings)
        and all(_is_advisory(finding) or _clears(finding, base_dir) for finding in findings)
    )


def _is_advisory(finding: JsonValue) -> bool:
    extra = finding.get("extra") if isinstance(finding, dict) else None
    severity = extra.get("severity") if isinstance(extra, dict) else None
    return isinstance(severity, str) and severity in ADVISORY_SEVERITIES


def _clears(finding: JsonValue, base_dir: Path) -> bool:
    """Clear a proved constant-SQL finding, and say so on stderr.

    Returns:
        True when the finding no longer blocks.
    """
    match finding:
        case {"check_id": rule_id, "path": path, "start": {"line": line}} if (
            is_constant_sql_finding(finding, base_dir)
        ):
            sys.stderr.write(f"NOTE: {path}:{line}: constant SQL proved, cleared {rule_id}\n")
            return True
    return False
