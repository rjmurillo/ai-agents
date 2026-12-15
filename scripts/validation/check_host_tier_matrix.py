"""Gate: the host tier matrix in two docs matches the CI smoke job list.

``README.md`` and ``docs/training/install-on-every-host.md`` each carry a tier
table (header cells ``Host``, ``Tier``, ``CI job``) that tells a reader how much
CI evidence backs each host. ``.github/workflows/plugin-cli-smoke.yml`` defines
the smoke legs (every job except ``changes``, ``authorize``, and ``smoke-result``).
A doc that claims a CI job the workflow lacks, a leg no doc mentions, or two docs
that disagree misleads the reader about what is verified. The gate checks:

  * each doc has exactly one tier table, with known tiers (``verified``,
    ``reduced surface``, ``experimental``), unique hosts, a job for every
    ``verified`` and ``reduced surface`` row, and no job on an ``experimental``
    row;
  * every job a doc names is a leg in the workflow, and every leg is named by a
    row of each doc;
  * the two docs list the same hosts with the same tier and job set;
  * every leg runs ``assert_smoke_ran.py`` with ``--require-pass`` and never
    ``--allow-skip-marker``; that step has ``if: always()`` and no
    ``continue-on-error``, and the job has no ``continue-on-error``, so a skip
    or failure cannot read as a pass;
  * no leg has an ``environment`` or ``secrets`` key, no leg names ``secrets``
    or ``github.token`` in a ``${{ }}`` expression, the workflow top-level
    ``env`` does not name ``secrets`` in one, and each leg's own ``permissions``
    is exactly ``{"contents": "read"}``, so every leg is credential-free;
  * every leg is in the ``needs`` list of ``smoke-result``, which passes
    ``${{ needs.<leg>.result }}`` through an environment variable that names a
    check in ``PRESETS["plugin-cli-smoke"]`` with expected value ``success``,
    and has a step that runs ``smoke_result.py --preset plugin-cli-smoke``. A
    red leg then turns the required check red.

Zero legs or zero hosts is a violation, not a pass. ``smoke_result`` loads when
the preset is read; a failed import or missing preset is a config error.

CLI::

    uv run python scripts/validation/check_host_tier_matrix.py [repo-root]

The workflow leg checks live in ``host_tier_matrix_legs.py``.

Exit codes (ADR-035):
    0 - Success (prints the hosts and legs examined)
    1 - Violation (one line per violation)
    2 - Config error (invalid root, workflow missing or not a mapping with a
        ``jobs`` mapping, doc missing, ``plugin-cli-smoke`` preset missing)
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from host_tier_matrix_legs import (
    NON_LEG_JOBS,
    PRESET_NAME,
    WORKFLOW,
    TierMatrixConfigError,
    leg_ids,
    load_workflow,
    preset_checks,
    read_text,
    workflow_env_violations,
    workflow_violations,
)

__all__ = ["PRESET_NAME", "WORKFLOW", "find_violations", "main"]


DOCS: tuple[str, ...] = ("README.md", "docs/training/install-on-every-host.md")

TIERS: tuple[str, ...] = ("verified", "reduced surface", "experimental")
_JOB_REQUIRED_TIERS = ("verified", "reduced surface")
_HEADER = ("Host", "Tier", "CI job")

_OK = 0
_VIOLATION = 1
_CONFIG_ERROR = 2

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_DELIMITER_CELL = re.compile(r"^:?-+:?$")
_BACKTICK_SPAN = re.compile(r"`([^`]+)`")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


class Row(NamedTuple):
    host: str
    tier: str
    jobs: tuple[str, ...]


class DocTable:
    """Tier tables found in one doc, and the rows of the single usable one."""

    def __init__(self) -> None:
        self.table_count = 0
        self.rows: list[Row] = []


def _split_cells(line: str) -> list[str]:
    body = line.strip()
    body = body.removeprefix("|").removesuffix("|")
    return [cell.strip() for cell in _UNESCAPED_PIPE.split(body)]


def _is_delimiter(line: str) -> bool:
    cells = _split_cells(line)
    return (
        line.strip().startswith("|")
        and bool(cells)
        and all(_DELIMITER_CELL.match(cell) for cell in cells)
    )


def _is_tier_header(line: str) -> bool:
    return line.strip().startswith("|") and tuple(_split_cells(line)[:3]) == _HEADER


def _unfenced_lines(text: str) -> list[str]:
    """Drop fenced code blocks.

    Returns:
        The lines of ``text`` that sit outside fenced code blocks.
    """
    kept: list[str] = []
    fence: str | None = None
    for line in text.splitlines():
        match = _FENCE.match(line)
        if match and fence is None:
            fence = match.group(1)[0]
        elif match and fence == match.group(1)[0]:
            fence = None
        elif fence is None:
            kept.append(line)
    return kept


def _to_row(line: str) -> Row:
    cells = _split_cells(line)
    cells += [""] * (3 - len(cells))
    jobs = tuple(span.strip() for span in _BACKTICK_SPAN.findall(cells[2]))
    return Row(host=cells[0], tier=cells[1], jobs=jobs)


def parse_tier_tables(text: str) -> DocTable:
    """Find the tier tables in Markdown ``text`` and parse the first one's rows.

    Returns:
        The table count and the rows of the first table.
    """
    lines = _unfenced_lines(text)
    result = DocTable()
    index = 0
    while index < len(lines):
        is_table = (
            _is_tier_header(lines[index])
            and index + 1 < len(lines)
            and _is_delimiter(lines[index + 1])
        )
        if not is_table:
            index += 1
            continue
        result.table_count += 1
        index += 2
        first = result.table_count == 1
        while index < len(lines) and lines[index].strip().startswith("|"):
            if first:
                result.rows.append(_to_row(lines[index]))
            index += 1
    return result


def _tier_violations(doc: str, row: Row, tier: str) -> list[str]:
    if tier not in TIERS:
        return [f"{doc}: host {row.host!r} has unknown tier {row.tier!r}"]
    if tier in _JOB_REQUIRED_TIERS and not row.jobs:
        return [f"{doc}: host {row.host!r} is {tier} but names no CI job"]
    if tier == "experimental" and row.jobs:
        return [
            f"{doc}: host {row.host!r} is experimental but names CI job(s) {', '.join(row.jobs)}"
        ]
    return []


def _row_violations(doc: str, row: Row, legs: set[str], *, duplicate: bool) -> list[str]:
    repeated = [f"{doc}: host {row.host!r} appears more than once"] if duplicate else []
    unknown_jobs = [
        f"{doc}: host {row.host!r} names job {job!r}, which is not a smoke leg in {WORKFLOW}"
        for job in row.jobs
        if job not in legs
    ]
    return repeated + _tier_violations(doc, row, row.tier.strip().casefold()) + unknown_jobs


def _doc_row_violations(doc: str, rows: list[Row], legs: set[str]) -> list[str]:
    return [
        violation
        for index, row in enumerate(rows)
        for violation in _row_violations(
            doc, row, legs, duplicate=row.host in {earlier.host for earlier in rows[:index]}
        )
    ]


def _doc_coverage_violations(doc: str, rows: list[Row], legs: set[str]) -> list[str]:
    named = {job for row in rows for job in row.jobs}
    return [
        f"{doc}: smoke leg {leg!r} is named by no row of the tier table"
        for leg in sorted(legs - named)
    ]


def _doc_violations(doc: str, table: DocTable, legs: set[str]) -> list[str]:
    if table.table_count == 0:
        return [f"{doc}: no tier table (header cells Host | Tier | CI job)"]
    if table.table_count > 1:
        return [f"{doc}: {table.table_count} tier tables found, expected exactly one"]
    return _doc_row_violations(doc, table.rows, legs) + _doc_coverage_violations(
        doc, table.rows, legs
    )


def _first_rows(rows: list[Row]) -> dict[str, Row]:
    by_host: dict[str, Row] = {}
    for row in rows:
        by_host.setdefault(row.host, row)
    return by_host


def _shared_host_violations(first: str, second: str, a: Row, b: Row) -> list[str]:
    violations: list[str] = []
    if a.tier.strip().casefold() != b.tier.strip().casefold():
        violations.append(
            f"docs disagree on host {a.host!r}: tier {a.tier!r} in {first}, {b.tier!r} in {second}"
        )
    if set(a.jobs) != set(b.jobs):
        violations.append(
            f"docs disagree on host {a.host!r}: jobs {sorted(a.jobs)} in {first}, "
            f"{sorted(b.jobs)} in {second}"
        )
    return violations


def _cross_doc_violations(first: str, a: list[Row], second: str, b: list[Row]) -> list[str]:
    left, right = _first_rows(a), _first_rows(b)
    violations = [
        f"docs disagree: host {host!r} is in {first} but not in {second}"
        for host in sorted(left.keys() - right.keys())
    ]
    violations += [
        f"docs disagree: host {host!r} is in {second} but not in {first}"
        for host in sorted(right.keys() - left.keys())
    ]
    for host in sorted(left.keys() & right.keys()):
        violations += _shared_host_violations(first, second, left[host], right[host])
    return violations


def find_violations(repo_root: Path) -> tuple[list[str], int, int]:
    """Check both docs and the workflow.

    Returns:
        ``(violations, hosts examined, legs examined)``. A missing or malformed
        input surfaces as ``TierMatrixConfigError`` from the loaders.
    """
    workflow, jobs = load_workflow(repo_root)
    checks = preset_checks()
    legs = leg_ids(jobs)
    tables = {doc: parse_tier_tables(read_text(repo_root, doc)) for doc in DOCS}
    violations: list[str] = []
    for doc, table in tables.items():
        violations += _doc_violations(doc, table, set(legs))
    usable = [doc for doc in DOCS if tables[doc].table_count == 1]
    if len(usable) == len(DOCS):
        first, second = DOCS
        violations += _cross_doc_violations(first, tables[first].rows, second, tables[second].rows)
    violations += workflow_env_violations(workflow)
    violations += workflow_violations(jobs, checks)
    hosts = {row.host for table in tables.values() for row in table.rows}
    if not legs:
        violations.append(f"{WORKFLOW}: no smoke legs (jobs other than {', '.join(NON_LEG_JOBS)})")
    if not hosts:
        violations.append("no hosts found in any tier table")
    return violations, len(hosts), len(legs)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point.

    Returns:
        An ADR-035 exit code.
    """
    args = argv if argv is not None else sys.argv[1:]
    repo_root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[2]
    if not repo_root.is_dir():
        print(f"[FAIL] Invalid repository root: {repo_root}", file=sys.stderr)
        return _CONFIG_ERROR
    try:
        violations, hosts, legs = find_violations(repo_root)
    except TierMatrixConfigError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return _CONFIG_ERROR
    if violations:
        print(
            f"[FAIL] {len(violations)} host tier matrix violation(s) "
            f"({hosts} hosts, {legs} legs examined):",
            file=sys.stderr,
        )
        for violation in violations:
            print(f"  {violation}", file=sys.stderr)
        return _VIOLATION
    print(f"[PASS] host tier matrix: {hosts} hosts, {legs} legs examined, 0 violations")
    return _OK


if __name__ == "__main__":
    raise SystemExit(main())
