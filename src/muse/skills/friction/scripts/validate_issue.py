"""Validate a friction issue body against schema v1.

Importable: ``validate(body) -> Result``. CLI: ``--body-file PATH`` (``-`` reads
stdin), prints one JSON object, exits 0 when valid, 1 when invalid, 2 on usage
errors (ADR-035).

``friction_schema.py`` parses the body. The factory improvement loop reads issues through
the same module, so this gate refuses a body that the loop cannot read.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

# The installed skill is flat, so the sibling imports by bare name from this directory.
# ``runpy.run_path`` and a module import do not put it on sys.path, so add it for the
# import only: loading this file must leave sys.path as it found it.
_HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, _HERE)
try:
    import friction_schema as schema
finally:
    sys.path.remove(_HERE)

EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2

LABEL_FRICTION = "friction"
LABEL_UNMEASURED = "friction:unmeasured"

FIX_TARGETS = (
    "skill files",
    "AGENTS.md and rules",
    "codebase",
    "environment and runner config",
    "model routing",
    "factory definition",
)

NATIVE_STATE_ERROR = "use the native relationship (--blocked-by) or a label"

_HEADER_CLASS = re.compile(r"^Friction class: `[^`\n]+`\. Source: `[^`\n]+`\.$", re.MULTILINE)
_HEADER_WINDOW = re.compile(r"^Scan window: (\S+) to (\S+)\.$", re.MULTILINE)
_COST_BASIS = re.compile(r" \((measured|estimated), \S.*\)")
_COST_REASON = re.compile(r"- Reason: \S.*")
_COST_CLOSING = re.compile(r"- Closing measurement: \S.*")
_COUNT_KEYS = frozenset({"failed_runs", "total_runs", "completed_runs", "failure_rate"})
_UNMEASURED = "unmeasured"
BULLET_ERROR = "use '- ' bullets, not '* '"
_ISSUE_REF = r"(?:#\d+|https?://\S+/(?:issues|pull)/\d+)"
_BLOCKER_PROSE = re.compile(
    rf"^\s*[-*]?\s*(blocked by|depends on|blocking|blocks)\b[^\n]*{_ISSUE_REF}", re.IGNORECASE
)
_HTML_STATE = re.compile(r"blocked|attempt|state", re.IGNORECASE)
# One comment span, across lines. An unterminated opener runs to the end of the body, as a renderer reads it.
_HTML_COMMENT = re.compile(r"<!--(.*?)(-->|\Z)", re.DOTALL)
_IDENTITY_SPAN = re.compile(r"\s*friction-key:[^\n]*")
# A traceable reference: a URL, an issue number, a backticked id or path, a commit hash, or a
# line labeled as one ("- trace: abc123", "- run id: 42").
_REFERENCE = re.compile(
    r"https?://\S+|(?<![\w&])#\d+\b|`[^`\s][^`]*`|(?<![\w/.-])(?=[0-9a-f]*\d)[0-9a-f]{7,40}(?![\w/.-])"
    r"|^- (?:trace(?: id)?|trace_id|run(?: id| url)?|run_id|session(?: id)?|record ids?"
    r"|link|url|issue|pr|commit|log|file):\s*\S",
    re.IGNORECASE,
)
_ROUND_HALF = Fraction(1, 2)
_ROUND_TENTH = Fraction(1, 20)


class Result(NamedTuple):
    valid: bool
    errors: list[str]
    unmeasured: bool
    labels: list[str]


def _nonblank(lines: list[str]) -> list[str]:
    return [line.strip() for line in lines if line.strip()]


def _parse_iso(value: str) -> datetime | None:
    """Parse an ISO-8601 date or timestamp on one time basis (a value with no zone is UTC).

    ``Z`` is spelled out because ``fromisoformat`` accepts it only from Python 3.11.

    Returns:
        An aware datetime, or None when ``value`` is not ISO-8601.
    """
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _check_window(body: str) -> list[str]:
    match = _HEADER_WINDOW.search(body)
    if not match:
        return ["missing line: Scan window: <ISO-8601> to <ISO-8601>."]
    start_text, end_text = match.groups()
    parsed = [_parse_iso(start_text), _parse_iso(end_text)]
    errors = [
        f"Scan window value is not an ISO-8601 timestamp: {text}"
        for text, value in zip((start_text, end_text), parsed, strict=True)
        if value is None
    ]
    start, end = parsed
    if start and end and end < start:
        errors.append(f"Scan window ends before it starts: {start_text} to {end_text}")
    return errors


def _check_header(body: str) -> list[str]:
    errors = []
    if not _HEADER_CLASS.search(body):
        errors.append("missing line: Friction class: `<class>`. Source: `<source>`.")
    return [*errors, *_check_window(body)]


def _is_cost(line: str) -> bool:
    row = schema.cost_row(line)
    return bool(row and schema.cost_number(row.value) is not None and row.rest.startswith(" ("))


def _is_count(line: str) -> bool:
    row = schema.count_row(line)
    return bool(row and row.key in _COUNT_KEYS)


def _is_required(line: str) -> bool:
    fixed = line == schema.UNMEASURED_COST
    text = _COST_REASON.fullmatch(line) or _COST_CLOSING.fullmatch(line)
    return fixed or bool(text) or _is_cost(line) or _is_count(line)


def _asterisk_errors(bullets: list[str]) -> list[str]:
    """Name each required line written with a ``* `` bullet.

    The schema reads only ``- `` bullets, so a ``* `` line of a required shape would be
    skipped. It fails here instead of passing silently.

    Returns:
        One error per such line.
    """
    return [
        f"{BULLET_ERROR}: {line}"
        for line in bullets
        if line.startswith("* ") and _is_required("- " + line[2:])
    ]


def _repeated_counts(bullets: list[str]) -> list[str]:
    # A count key that appears twice leaves two values, and the loop reads neither.
    names = [row.key for row in map(schema.count_row, bullets) if row and row.key in _COUNT_KEYS]
    return [
        f"Evidence repeats {name} ({names.count(name)} lines), keep one"
        for name in dict.fromkeys(names)
        if names.count(name) > 1
    ]


def _check_unmeasured_cost(section: schema.Section) -> list[str]:
    lines = _nonblank(section.lines)
    shapes = (re.compile(re.escape(schema.UNMEASURED_COST)), _COST_REASON, _COST_CLOSING)
    repeats = [
        found for shape in shapes if len(found := [x for x in lines if shape.fullmatch(x)]) > 1
    ]
    if repeats:
        return [
            f"Measured cost repeats a line, line repeated {len(found)} times: {found[0]}"
            for found in repeats
        ]
    if any(map(_is_cost, lines)):
        return ["Measured cost mixes number lines with 'cost: unmeasured'"]
    # Every line has to be a bullet the schema reads: not fenced, not indented as code.
    exact = lines == section.bullets and len(lines) == len(shapes)
    if not exact or not all(s.fullmatch(x) for s, x in zip(shapes, lines, strict=True)):
        return [
            (
                "unmeasured cost must be exactly three lines: "
                "'- cost: unmeasured', '- Reason: <why>', '- Closing measurement: <what>'"
            )
        ]
    return []


def _cost_line_error(line: str) -> str:
    row = schema.cost_row(line)
    if not row or not _is_cost(line):
        return f"unrecognized cost line: {line}"
    if not _COST_BASIS.fullmatch(row.rest):
        return f"cost line must say measured or estimated first in parentheses: {line}"
    return ""


def _cost_total(lines: list[str]) -> float:
    # The loop adds up the lines of one cost part, so the limit holds for the sum.
    rows = [row for row in map(schema.cost_row, lines) if row]
    return sum(schema.cost_number(row.value) or 0.0 for row in rows)


def _has_loop_unit(lines: list[str]) -> bool:
    return any(row.unit in schema.COST_UNITS for row in map(schema.cost_row, lines) if row)


def _check_measured_cost(bullets: list[str]) -> list[str]:
    lines = [line for line in bullets if line.startswith("- ")]
    if not lines:
        return ["Measured cost has no '- <number> <unit> (measured|estimated, <basis>)' line"]
    errors = [error for line in lines if (error := _cost_line_error(line))]
    if not _has_loop_unit(lines):
        units = ", ".join(sorted(schema.COST_UNITS))
        errors.append(f"Measured cost needs a line with a unit the factory loop counts: {units}")
    if _cost_total(lines) > schema.MAX_COST_VALUE:
        errors.append(
            f"Measured cost adds up to more than {schema.MAX_COST_VALUE}, "
            "the most the factory loop reads"
        )
    return errors


def _check_cost(section: schema.Section | None) -> tuple[list[str], bool]:
    if section is None:
        return ["missing section: ## Measured cost"], False
    bullets = section.bullets
    errors = _asterisk_errors(bullets)
    if schema.is_unmeasured(section):
        return [*errors, *_check_unmeasured_cost(section)], True
    return [*errors, *_check_measured_cost(bullets)], False


def _parse_counts(bullets: list[str]) -> dict[str, str]:
    """Read the count keys.

    ``total_runs`` is the canonical key that new filings write. A
    ``completed_runs`` line is a read alias for it, used only when the body has
    no ``total_runs`` line.

    Returns:
        The count keys with their raw values.
    """
    counts: dict[str, str] = {}
    for row in map(schema.count_row, bullets):
        if row and row.key in _COUNT_KEYS:
            counts.setdefault(row.key, row.value)
    if "total_runs" not in counts and "completed_runs" in counts:
        counts["total_runs"] = counts["completed_runs"]
    counts.pop("completed_runs", None)
    return counts


def _rate_errors(failed: int, total: int, rate: str) -> list[str]:
    parts = schema.rate_parts(rate)
    if parts is None:
        return ["failure_rate must look like '<failed>/<total> (<pct>%)'"]
    try:
        # CPython raises ValueError for a number past its digit limit.
        rate_failed, rate_total = int(parts.failed), int(parts.total)
        pct = Fraction(parts.percent)
    except ValueError:
        return ["failure_rate holds a number too large to read"]
    if (rate_failed, rate_total) != (failed, total):
        mismatch = f"failure_rate {rate_failed}/{rate_total} does not match "
        return [mismatch + f"failed_runs {failed} and total_runs {total}"]
    exact = Fraction(100 * failed, total)
    limit = _ROUND_TENTH if "." in parts.percent else _ROUND_HALF
    if abs(pct - exact) > limit:
        return [f"failure_rate pct {parts.percent} is not round(100*{failed}/{total})"]
    return []


def _check_numeric_counts(counts: dict[str, str]) -> list[str]:
    texts = (counts["failed_runs"], counts["total_runs"])
    numbers = [n for text in texts if (n := schema.plain_count(text)) is not None]
    if len(numbers) != len(texts):
        return [
            "failed_runs and total_runs must be integers in plain digits, or all three unmeasured"
        ]
    failed, total = numbers
    if not 0 < total <= schema.MAX_COUNT:
        return [f"total_runs must be greater than 0 and at most {schema.MAX_COUNT}"]
    if failed > total:
        return [f"failed_runs {failed} is greater than total_runs {total}"]
    return _rate_errors(failed, total, counts["failure_rate"])


def _check_counts(counts: dict[str, str], *, cost_unmeasured: bool) -> list[str]:
    names = ("failed_runs", "total_runs", "failure_rate")
    if any(name not in counts for name in names):
        return [f"missing evidence line: - {n}: ..." for n in names if n not in counts]
    flags = [counts[name] == _UNMEASURED for name in names]
    if any(flags) and not all(flags):
        return ["failed_runs, total_runs, failure_rate: all three unmeasured or none"]
    if not all(flags):
        return _check_numeric_counts(counts)
    needs = "unmeasured counts need 'cost: unmeasured' in ## Measured cost"
    return [] if cost_unmeasured else [needs]


def _check_evidence(section: schema.Section | None, *, cost_unmeasured: bool) -> list[str]:
    if section is None:
        return ["missing section: ## Evidence"]
    bullets = section.bullets
    errors = [
        *_asterisk_errors(bullets),
        *_repeated_counts(bullets),
        *_check_counts(_parse_counts(bullets), cost_unmeasured=cost_unmeasured),
    ]
    others = [line for line in _nonblank(section.lines) if not _is_count(line)]
    if not any(_REFERENCE.search(line) for line in others):
        errors.append(
            "Evidence needs at least one more line with a trace id, run URL, issue number, or link"
        )
    return errors


def _check_root_cause(section: schema.Section | None) -> list[str]:
    if section is None:
        return ["missing section: ## Suspected root cause"]
    if not _nonblank(section.lines):
        return ["## Suspected root cause is empty"]
    return []


def _target_of(line: str) -> str | None:
    # The fix target a line names, with an optional list bullet, or None for any other line.
    text = re.sub(r"^[-*]\s+", "", line)
    return next((t for t in FIX_TARGETS if text.startswith(f"{t}: ")), None)


def _check_fix_target(section: schema.Section | None) -> list[str]:
    if section is None:
        return ["missing section: ## Fix target"]
    lines = _nonblank(section.lines)
    first = lines[0] if lines else ""
    shape = f"Fix target must be '<target>: <detail>' with target one of: {', '.join(FIX_TARGETS)}"
    if not any(first.startswith(f"{t}: ") and first[len(t) + 2 :].strip() for t in FIX_TARGETS):
        return [shape]
    # The section reads as one target. A second entry, in the same section or merged in from
    # a repeated heading, would leave the parsers to pick one.
    extra = [line for line in lines[1:] if _target_of(line)]
    if extra:
        return [f"Fix target names more than one target, keep one: {extra[0]}"]
    return []


def _check_native_state(body: str) -> list[str]:
    errors = [
        f"blocker or dependency recorded as prose ({NATIVE_STATE_ERROR}): {line.strip()}"
        for line in body.splitlines()
        if _BLOCKER_PROSE.match(line)
    ]
    # Only text inside a comment span counts, so prose that says "state" beside a source
    # marker passes, and a state word on the line after "<!--" does not. Each span is checked
    # alone: the one-line, closed friction-key span is exempt, and a state comment next to it
    # is not.
    for span in _HTML_COMMENT.finditer(body):
        inner, closer = span.groups()
        if closer and _IDENTITY_SPAN.fullmatch(inner):
            continue
        if _HTML_STATE.search(inner):
            shown = " ".join(span.group(0).split())
            errors.append(f"HTML comment holds a state word ({NATIVE_STATE_ERROR}): {shown}")
    return errors


def _check_override(body: str) -> list[str]:
    # The loop reads a friction-finding block instead of the sections this gate checked.
    if not schema.FINDING_FENCE.search(body):
        return []
    return ["remove the friction-finding block: the factory loop reads it instead of schema v1"]


def validate(body: str) -> Result:
    """Check ``body`` against schema v1 and the native-state rule.

    Returns:
        The verdict, every error found, the unmeasured flag, and the required labels.
    """
    body = schema.normalize(body)
    sections = schema.sections(body)
    cost_errors, unmeasured = _check_cost(sections.get(schema.COST_SECTION))
    errors = [
        *_check_header(schema.unfenced(body)),
        *cost_errors,
        *_check_evidence(sections.get(schema.EVIDENCE_SECTION), cost_unmeasured=unmeasured),
        *_check_root_cause(sections.get(schema.ROOT_CAUSE_SECTION)),
        *_check_fix_target(sections.get("Fix target")),
        *_check_native_state(body),
        *_check_override(body),
    ]
    labels = [LABEL_FRICTION, *([LABEL_UNMEASURED] if unmeasured else [])]
    return Result(not errors, errors, unmeasured, labels)


def _read_body(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a friction issue body (schema v1).")
    parser.add_argument("--body-file", required=True, help="Body path, or - for stdin")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    try:
        body = _read_body(args.body_file)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"cannot read body: {exc}", file=sys.stderr)
        return EXIT_USAGE
    result = validate(body)
    print(json.dumps(result._asdict()))
    return EXIT_OK if result.valid else EXIT_INVALID


if __name__ == "__main__":
    sys.exit(main())
