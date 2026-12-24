"""Severity policy for local Semgrep scans."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, TypeAlias

if TYPE_CHECKING:
    from collections.abc import Callable

ADVISORY_SEVERITIES = frozenset({"WARNING", "MEDIUM", "INFO", "LOW", "INVENTORY", "EXPERIMENT"})
JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"


def findings_are_nonblocking(
    report: dict[str, JsonValue], constant_sql_location: Callable[[JsonValue], str | None]
) -> bool:
    """Check every finding in a verified report.

    ``constant_sql_location`` returns the location of a finding whose SQL the
    source proves constant, or None. A report that passes prints a note for each
    finding cleared that way.

    Returns:
        True if the report contains findings and each is a known advisory or
        holds SQL that the source proves constant.
    """
    results = report.get("results")
    findings = results if isinstance(results, list) else []
    cleared: list[str] = []
    for finding in findings:
        if _is_advisory(finding):
            continue
        location = constant_sql_location(finding)
        if location is None:
            return False
        cleared.append(location)
    sys.stderr.writelines(
        f"NOTE: {location}: cleared, the file proves this SQL constant\n" for location in cleared
    )
    return bool(findings)


def _is_advisory(finding: JsonValue) -> bool:
    extra = finding.get("extra") if isinstance(finding, dict) else None
    severity = extra.get("severity") if isinstance(extra, dict) else None
    return isinstance(severity, str) and severity in ADVISORY_SEVERITIES
