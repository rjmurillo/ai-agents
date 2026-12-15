#!/usr/bin/env python3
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
  * no leg has an ``environment`` key, and neither a leg nor the workflow
    top-level ``env`` uses the word ``secrets`` in a ``${{ }}`` expression, so
    every leg is credential-free;
  * every leg is in the ``needs`` list of ``smoke-result``, which passes
    ``${{ needs.<leg>.result }}`` through an environment variable that names a
    check in ``PRESETS["plugin-cli-smoke"]`` with expected value ``success``,
    and has a step that runs ``smoke_result.py --preset plugin-cli-smoke``. A
    red leg then turns the required check red.

Zero legs or zero hosts is a violation, not a pass. ``smoke_result`` loads when
the preset is read; a failed import or missing preset is a config error.

CLI::

    uv run python scripts/validation/check_host_tier_matrix.py [repo-root]

Exit codes (ADR-035):
    0 - Success (prints the hosts and legs examined)
    1 - Violation (one line per violation)
    2 - Config error (invalid root, workflow missing or not a mapping with a
        ``jobs`` mapping, doc missing, ``plugin-cli-smoke`` preset missing)
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

WORKFLOW = ".github/workflows/plugin-cli-smoke.yml"
DOCS: tuple[str, ...] = ("README.md", "docs/training/install-on-every-host.md")
PRESET_NAME = "plugin-cli-smoke"
RESULT_JOB = "smoke-result"
# Every other job in the workflow is a smoke leg.
NON_LEG_JOBS: tuple[str, ...] = ("changes", "authorize", RESULT_JOB)
_ASSERT_SCRIPT = "assert_smoke_ran.py"
_ASSERT_IF = "always()"
_EXPECTED_RESULT = "success"

TIERS: tuple[str, ...] = ("verified", "reduced surface", "experimental")
_JOB_REQUIRED_TIERS = ("verified", "reduced surface")
_HEADER = ("Host", "Tier", "CI job")
_CHECK_FLAGS = ("--skippable-check", "--check")

_OK = 0
_VIOLATION = 1
_CONFIG_ERROR = 2

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_DELIMITER_CELL = re.compile(r"^:?-+:?$")
_BACKTICK_SPAN = re.compile(r"`([^`]+)`")
_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
_EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
_SECRETS_WORD = re.compile(r"\bsecrets\b")
_PRESET_STEP = re.compile(
    r"(?<![\w.-])smoke_result\.py(?:[^\n]|\\\n)*?--preset[ =]+"
    + re.escape(PRESET_NAME)
    + r"(?![\w-])"
)


class TierMatrixConfigError(Exception):
    """An input is missing or not the expected shape, so the gate cannot run."""


@dataclass(frozen=True)
class Row:
    host: str
    tier: str
    jobs: tuple[str, ...]


@dataclass
class DocTable:
    """Tier tables found in one doc, and the rows of the single usable one."""

    table_count: int = 0
    rows: list[Row] = field(default_factory=list)


def _split_cells(line: str) -> list[str]:
    body = line.strip()
    body = body.removeprefix("|").removesuffix("|")
    return [cell.strip() for cell in _UNESCAPED_PIPE.split(body)]


def _is_delimiter(line: str) -> bool:
    if not line.strip().startswith("|"):
        return False
    cells = _split_cells(line)
    return bool(cells) and all(_DELIMITER_CELL.match(cell) for cell in cells)


def _is_tier_header(line: str) -> bool:
    if not line.strip().startswith("|"):
        return False
    return tuple(_split_cells(line)[:3]) == _HEADER


def _unfenced_lines(text: str) -> list[str]:
    """Return the lines of ``text`` that sit outside fenced code blocks."""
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
    """Find the tier tables in Markdown ``text`` and parse the first one's rows."""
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


def _read_text(repo_root: Path, rel: str) -> str:
    path = repo_root / rel
    if not path.is_file():
        msg = f"file not found: {rel}"
        raise TierMatrixConfigError(msg)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        msg = f"cannot read {rel}: {exc}"
        raise TierMatrixConfigError(msg) from exc


def _load_workflow(repo_root: Path) -> tuple[dict[str, object], dict[str, object]]:
    """Return the workflow mapping and its ``jobs`` mapping with string keys."""
    text = _read_text(repo_root, WORKFLOW)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        msg = f"{WORKFLOW} is not valid YAML: {exc}"
        raise TierMatrixConfigError(msg) from exc
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(data, dict) or not isinstance(jobs, dict):
        msg = f"{WORKFLOW} is not a YAML mapping with a 'jobs' mapping"
        raise TierMatrixConfigError(msg)
    return data, {str(key): value for key, value in jobs.items()}


def _preset_checks() -> dict[str, str]:
    """Map each check env name in the preset to its expected value.

    ``smoke_result`` loads here, not at module load, so a missing or broken file
    is a config error (exit 2) and not a traceback.
    """
    try:
        from smoke_result import PRESETS
    except Exception as exc:
        msg = f"cannot import PRESETS from scripts/validation/smoke_result.py: {exc!r}"
        raise TierMatrixConfigError(msg) from exc
    preset = PRESETS.get(PRESET_NAME)
    if preset is None:
        msg = f"preset {PRESET_NAME!r} not found in scripts/validation/smoke_result.py"
        raise TierMatrixConfigError(msg)
    checks: dict[str, str] = {}
    for index, item in enumerate(preset[:-2]):
        if item in _CHECK_FLAGS:
            checks[preset[index + 1]] = preset[index + 2]
    return checks


def _leg_ids(jobs: dict[str, object]) -> list[str]:
    return [key for key in jobs if key not in NON_LEG_JOBS]


def _steps(job: object) -> list[dict[str, object]]:
    steps = job.get("steps") if isinstance(job, dict) else None
    if not isinstance(steps, list):
        return []
    return [step for step in steps if isinstance(step, dict)]


def _as_text(value: object) -> str:
    return yaml.safe_dump(value, default_flow_style=False, sort_keys=True)


def _doc_row_violations(doc: str, rows: list[Row], legs: set[str]) -> list[str]:
    violations: list[str] = []
    seen: set[str] = set()
    for row in rows:
        tier = row.tier.strip().casefold()
        if row.host in seen:
            violations.append(f"{doc}: host {row.host!r} appears more than once")
        seen.add(row.host)
        if tier not in TIERS:
            violations.append(f"{doc}: host {row.host!r} has unknown tier {row.tier!r}")
        elif tier in _JOB_REQUIRED_TIERS and not row.jobs:
            violations.append(f"{doc}: host {row.host!r} is {tier} but names no CI job")
        elif tier == "experimental" and row.jobs:
            violations.append(
                f"{doc}: host {row.host!r} is experimental but names CI job(s) "
                f"{', '.join(row.jobs)}"
            )
        for job in row.jobs:
            if job not in legs:
                violations.append(
                    f"{doc}: host {row.host!r} names job {job!r}, which is not a "
                    f"smoke leg in {WORKFLOW}"
                )
    return violations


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


def _is_assert_step(step: dict[str, object]) -> bool:
    run = str(step.get("run", ""))
    return _ASSERT_SCRIPT in run and "--require-pass" in run


def _assert_step_violations(leg: str, step: dict[str, object]) -> list[str]:
    violations: list[str] = []
    if "continue-on-error" in step and step["continue-on-error"] is not False:
        violations.append(f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step has continue-on-error")
    if str(step.get("if", "")).strip() != _ASSERT_IF:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step must have if: {_ASSERT_IF}"
        )
    return violations


def _leg_smoke_violations(leg: str, job: object) -> list[str]:
    violations: list[str] = []
    assert_steps = [step for step in _steps(job) if _is_assert_step(step)]
    if not assert_steps:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} has no step that runs {_ASSERT_SCRIPT} with --require-pass"
        )
    for step in assert_steps:
        violations += _assert_step_violations(leg, step)
    if (
        isinstance(job, dict)
        and "continue-on-error" in job
        and job["continue-on-error"] is not False
    ):
        violations.append(f"{WORKFLOW}: leg {leg!r} has job-level continue-on-error")
    if any("--allow-skip-marker" in _as_text(step) for step in _steps(job)):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses --allow-skip-marker")
    return violations


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _uses_secrets(value: object) -> bool:
    """Return True when any ``${{ }}`` expression in ``value`` names ``secrets``."""
    return any(
        _SECRETS_WORD.search(body) for text in _strings(value) for body in _EXPRESSION.findall(text)
    )


def _leg_credential_violations(leg: str, job: object) -> list[str]:
    violations: list[str] = []
    if isinstance(job, dict) and "environment" in job:
        violations.append(f"{WORKFLOW}: leg {leg!r} has an 'environment' key")
    if _uses_secrets(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses secrets in an expression")
    return violations


def _workflow_env_violations(workflow: dict[str, object]) -> list[str]:
    if _uses_secrets(workflow.get("env")):
        return [f"{WORKFLOW}: workflow-level env uses secrets in an expression"]
    return []


def _needs_list(job: object) -> list[str]:
    needs = job.get("needs") if isinstance(job, dict) else None
    if isinstance(needs, str):
        return [needs]
    if isinstance(needs, list):
        return [str(item) for item in needs]
    return []


def _result_env(job: object) -> dict[str, str]:
    env: dict[str, str] = {}
    for step in _steps(job):
        step_env = step.get("env")
        if isinstance(step_env, dict):
            env.update({str(key): str(value).strip() for key, value in step_env.items()})
    return env


def _leg_result_violations(
    leg: str, needs: list[str], env: dict[str, str], checks: dict[str, str]
) -> list[str]:
    violations: list[str] = []
    if leg not in needs:
        violations.append(f"{WORKFLOW}: leg {leg!r} is missing from needs of {RESULT_JOB!r}")
    expected = "${{ needs." + leg + ".result }}"
    names = [name for name, value in env.items() if value == expected]
    known = [name for name in names if name in checks]
    if not names:
        violations.append(f"{WORKFLOW}: {RESULT_JOB!r} has no env entry set to {expected!r}")
    elif not known:
        violations.append(
            f"{WORKFLOW}: env entry {names[0]!r} for leg {leg!r} is not a check name "
            f"in PRESETS[{PRESET_NAME!r}]"
        )
    elif not any(checks[name] == _EXPECTED_RESULT for name in known):
        violations.append(
            f"{WORKFLOW}: check {known[0]!r} for leg {leg!r} in PRESETS[{PRESET_NAME!r}] "
            f"expects {checks[known[0]]!r}, not {_EXPECTED_RESULT!r}"
        )
    return violations


def _preset_step_violations(result_job: object) -> list[str]:
    runs = (str(step.get("run", "")) for step in _steps(result_job))
    if any(_PRESET_STEP.search(run) for run in runs):
        return []
    return [
        f"{WORKFLOW}: {RESULT_JOB!r} has no step that runs smoke_result.py "
        f"with --preset {PRESET_NAME}"
    ]


def _workflow_violations(jobs: dict[str, object], checks: dict[str, str]) -> list[str]:
    legs = _leg_ids(jobs)
    result_job = jobs.get(RESULT_JOB)
    if result_job is None:
        return [f"{WORKFLOW}: job {RESULT_JOB!r} is missing"]
    needs, env = _needs_list(result_job), _result_env(result_job)
    violations = _preset_step_violations(result_job)
    for leg in legs:
        violations += _leg_smoke_violations(leg, jobs[leg])
        violations += _leg_credential_violations(leg, jobs[leg])
        violations += _leg_result_violations(leg, needs, env, checks)
    return violations


def find_violations(repo_root: Path) -> tuple[list[str], int, int]:
    """Return ``(violations, hosts examined, legs examined)``.

    Raises ``TierMatrixConfigError`` when an input is missing or malformed.
    """
    workflow, jobs = _load_workflow(repo_root)
    checks = _preset_checks()
    legs = _leg_ids(jobs)
    tables = {doc: parse_tier_tables(_read_text(repo_root, doc)) for doc in DOCS}
    violations: list[str] = []
    for doc, table in tables.items():
        violations += _doc_violations(doc, table, set(legs))
    usable = [doc for doc in DOCS if tables[doc].table_count == 1]
    if len(usable) == len(DOCS):
        first, second = DOCS
        violations += _cross_doc_violations(first, tables[first].rows, second, tables[second].rows)
    violations += _workflow_env_violations(workflow)
    violations += _workflow_violations(jobs, checks)
    hosts = {row.host for table in tables.values() for row in table.rows}
    if not legs:
        violations.append(f"{WORKFLOW}: no smoke legs (jobs other than {', '.join(NON_LEG_JOBS)})")
    if not hosts:
        violations.append("no hosts found in any tier table")
    return violations, len(hosts), len(legs)


def validate_host_tier_matrix(repo_root: Path) -> bool:
    """Return True when the tier matrix and the smoke legs agree.

    Entry point for the ``validate_*(repo_root) -> bool`` contract used by
    ``pre_pr.py``. A config error returns False: the gate could not run.
    """
    return main([str(repo_root)]) == _OK


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns an ADR-035 exit code."""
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
