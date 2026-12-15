"""Characterization of the console report of the CWE-78 scanner.

The per-finding blocks print in severity order (CRITICAL, HIGH, MEDIUM, LOW).
Findings of one severity keep their input order, and an unknown severity prints
with the MEDIUM findings.
"""

from __future__ import annotations

from typing import Any

from tests.require_support import require_equal
from tests.test_security_scan_vulnerabilities import scanner


def _vulnerability(title: str, severity: str) -> Any:
    return scanner.Vulnerability(
        cwe="CWE-78",
        title=title,
        file="run.sh",
        line=7,
        code="eval $x",
        pattern="eval",
        severity=severity,
        recommendation=f"fix {title}",
    )


def test_console_output_orders_vulnerability_blocks_by_severity() -> None:
    result = scanner.ScanResult(
        files_scanned=1,
        vulnerabilities=[
            _vulnerability("low", "LOW"),
            _vulnerability("info", "INFO"),
            _vulnerability("high-1", "HIGH"),
            _vulnerability("crit", "CRITICAL"),
            _vulnerability("med", "MEDIUM"),
            _vulnerability("high-2", "HIGH"),
        ],
    )

    lines = scanner.format_console_output(result).split("\n")

    titles = [line for line in lines if line.startswith("[CWE-78] ")]
    require_equal(
        titles,
        [f"[CWE-78] {name}" for name in ("crit", "high-1", "high-2", "info", "med", "low")],
    )
    first = lines.index("[CWE-78] high-1")
    require_equal(
        lines[first : first + 7],
        [
            "[CWE-78] high-1",
            "  File: run.sh:7",
            "  Pattern: eval",
            "  Code: eval $x",
            "  Severity: HIGH",
            "  Recommendation: fix high-1",
            "",
        ],
    )
