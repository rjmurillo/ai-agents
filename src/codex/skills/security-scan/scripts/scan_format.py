"""Console formatting for the security scanner.

Extracted from ``scan_vulnerabilities.py`` (issue #1848) and decomposed so the
public ``format_console_output`` sergeant stays under cyclomatic complexity 10.
The refactor keeps the normal clean-scan and vulnerability-scan output stable.
When read errors are present, the summary reports the scan-error exit code so
console output matches the process exit code.

The formatter takes the scan result by duck typing (it reads ``result.errors``,
``result.vulnerabilities``, ``result.files_scanned``, ``result.suppressed`` and
each vuln's fields) so it does not import ``ScanResult``/``Vulnerability`` from
the main module, which would create an import cycle. Exit-code constants come
from the shared ``scan_constants`` module for the same reason.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Protocol

from scan_constants import EXIT_ERROR, EXIT_VULNERABILITIES

if TYPE_CHECKING:
    from collections.abc import Sequence

_SEVERITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class _VulnerabilityLike(Protocol):
    cwe: str
    title: str
    file: str
    line: int
    pattern: str
    code: str
    severity: str
    recommendation: str


class _ScanResultLike(Protocol):
    errors: list[str]
    files_scanned: int
    suppressed: list[str]

    @property
    def vulnerabilities(self) -> Sequence[_VulnerabilityLike]:
        """The vulnerabilities to report, read-only."""
        ...


def format_console_output(result: _ScanResultLike) -> str:
    """Format scan result for console output.

    Returns:
        The report text, one line per entry, joined with newlines.
    """
    output = ["=== Security Vulnerability Scan ===", ""]

    _append_errors(output, result)

    if not result.vulnerabilities:
        _append_no_vulnerabilities(output, result)
        return "\n".join(output)

    _append_vulnerability_details(output, result)
    _append_summary(output, result)

    return "\n".join(output)


def _append_errors(output: list[str], result: _ScanResultLike) -> None:
    """Append the error block, if any errors were collected."""
    if not result.errors:
        return
    output.append("Errors:")
    output.extend(f"  {error}" for error in result.errors)
    output.append("")


def _append_no_vulnerabilities(output: list[str], result: _ScanResultLike) -> None:
    """Append the clean-scan summary used when no vulnerabilities were found."""
    output.extend([f"Files scanned: {result.files_scanned}", "No vulnerabilities found."])
    if result.suppressed:
        output.append(f"Suppressed findings: {len(result.suppressed)}")
    if result.errors:
        output.extend(["", f"Exit code: {EXIT_ERROR} (scan error)"])


def _severity_bucket(vuln: _VulnerabilityLike) -> str:
    """Group a vulnerability by severity.

    Returns:
        The severity name, or MEDIUM when the severity is not in the known order.
    """
    return vuln.severity if vuln.severity in _SEVERITY_ORDER else "MEDIUM"


def _vulnerability_block(vuln: _VulnerabilityLike) -> list[str]:
    """Build the detail lines of one vulnerability.

    Returns:
        The detail lines, ending with a blank line.
    """
    return [
        f"[{vuln.cwe}] {vuln.title}",
        f"  File: {vuln.file}:{vuln.line}",
        f"  Pattern: {vuln.pattern}",
        f"  Code: {vuln.code}",
        f"  Severity: {vuln.severity}",
        f"  Recommendation: {vuln.recommendation}",
        "",
    ]


def _append_vulnerability_details(output: list[str], result: _ScanResultLike) -> None:
    """Append per-vulnerability detail blocks, grouped by severity."""
    by_severity = {
        severity: [vuln for vuln in result.vulnerabilities if _severity_bucket(vuln) == severity]
        for severity in _SEVERITY_ORDER
    }
    output.extend(
        line
        for severity in _SEVERITY_ORDER
        for vuln in by_severity[severity]
        for line in _vulnerability_block(vuln)
    )


def _append_summary(output: list[str], result: _ScanResultLike) -> None:
    """Append the summary block with counts and the exit-code line."""
    output.extend(
        [
            "=== Summary ===",
            f"Files scanned: {result.files_scanned}",
            f"Vulnerabilities found: {len(result.vulnerabilities)}",
        ]
    )

    cwe_counts = Counter(vuln.cwe for vuln in result.vulnerabilities)
    output.extend(
        f"  {cwe} (Command Injection): {count}" for cwe, count in sorted(cwe_counts.items())
    )

    if result.suppressed:
        output.append(f"Suppressed findings: {len(result.suppressed)}")

    exit_line = (
        f"Exit code: {EXIT_ERROR} (scan error)"
        if result.errors
        else f"Exit code: {EXIT_VULNERABILITIES} (vulnerabilities detected)"
    )
    output.extend(["", exit_line])
