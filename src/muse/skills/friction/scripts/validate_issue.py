"""Validate a friction issue body against schema v1.

Importable: ``validate(body) -> Result``. CLI: ``--body-file PATH`` (``-`` reads
stdin), prints one JSON object, exits 0 when valid, 1 when invalid, 2 on usage
errors (ADR-035).

The line shapes here are the contract that the friction judge and the factory
improvement loop parse. Change them only together with those parsers.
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
_SECTION_HEADING = re.compile(r"^## (.+?)\s*$")
_NUMBER = r"\d[\d,]*(?:\.\d+)?"
_COST_LINE = re.compile(rf"^- {_NUMBER} \w+ \((measured|estimated), \S.*\)$")
_COST_PREFIX = re.compile(rf"^- {_NUMBER} \w+ \(")
_COST_UNMEASURED = re.compile(r"^- cost: unmeasured$")
_COST_REASON = re.compile(r"^- Reason: \S.*$")
_COST_CLOSING = re.compile(r"^- Closing measurement: \S.*$")
_COUNT_LINE = re.compile(r"^- (failed_runs|total_runs|completed_runs|failure_rate): (.*?)\s*$")
_RATE = re.compile(r"^(\d+)/(\d+) \((\d+(?:\.\d)?)%\)$")
_UNMEASURED = "unmeasured"
BULLET_ERROR = "use '- ' bullets, not '* '"
_REQUIRED_LINES = (
    _COST_LINE,
    _COST_PREFIX,
    _COST_UNMEASURED,
    _COST_REASON,
    _COST_CLOSING,
    _COUNT_LINE,
)
_ISSUE_REF = r"(?:#\d+|https?://\S+/(?:issues|pull)/\d+)"
_BLOCKER_PROSE = re.compile(
    rf"^\s*[-*]?\s*(blocked by|depends on|blocking|blocks)\b[^\n]*{_ISSUE_REF}", re.IGNORECASE
)
# The count syntax both this gate and the factory parser read: plain digits, at most 25,
# the longest count the factory's whole-number pattern reads.
_DIGITS = re.compile(r"\d{1,25}")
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


def _split_sections(body: str) -> dict[str, list[str]]:
    """Map each ``## `` heading to its lines, up to the next ``## `` heading.

    Returns:
        Section title to the raw lines under it.
    """
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in body.splitlines():
        heading = _SECTION_HEADING.match(line)
        if heading:
            current = sections.setdefault(heading.group(1), [])
        elif current is not None:
            current.append(line)
    return sections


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


def _asterisk_errors(lines: list[str]) -> list[str]:
    """Name each required line written with a ``* `` bullet.

    The loop's parser reads only ``- `` bullets, so a ``* `` line of a required
    shape would be skipped there. It fails here instead of passing silently.

    Returns:
        One error per such line.
    """
    errors = []
    for line in lines:
        dashed = "- " + line[2:]
        if line.startswith("* ") and any(shape.match(dashed) for shape in _REQUIRED_LINES):
            errors.append(f"{BULLET_ERROR}: {line}")
    return errors


def _repeated(lines: list[str], shapes: tuple[re.Pattern[str], ...]) -> list[str]:
    # The first line of each shape that appears more than once. The loop's parser
    # keeps one of them, so a repeat could carry a value the gate never checked.
    errors = []
    for shape in shapes:
        matches = [line for line in lines if shape.match(line)]
        if len(matches) > 1:
            errors.append(f"line repeated {len(matches)} times: {matches[0]}")
    return errors


def _repeated_counts(lines: list[str]) -> list[str]:
    # A count key that appears twice. The first one wins in ``_parse_counts``, so a
    # second value would pass the gate unread.
    names = [m.group(1) for m in map(_COUNT_LINE.match, lines) if m]
    return [
        f"Evidence repeats {name} ({names.count(name)} lines), keep one"
        for name in dict.fromkeys(names)
        if names.count(name) > 1
    ]


def _check_unmeasured_cost(lines: list[str]) -> list[str]:
    shapes = (_COST_UNMEASURED, _COST_REASON, _COST_CLOSING)
    repeats = _repeated(lines, shapes)
    if repeats:
        return [f"Measured cost repeats a line, {message}" for message in repeats]
    if any(_COST_LINE.match(line) for line in lines):
        return ["Measured cost mixes number lines with 'cost: unmeasured'"]
    if len(lines) != len(shapes) or not all(s.match(x) for s, x in zip(shapes, lines, strict=True)):
        return [
            (
                "unmeasured cost must be exactly three lines: "
                "'- cost: unmeasured', '- Reason: <why>', '- Closing measurement: <what>'"
            )
        ]
    return []


def _check_measured_cost(lines: list[str]) -> list[str]:
    errors = []
    found = 0
    for line in lines:
        if _COST_LINE.match(line):
            found += 1
        elif _COST_PREFIX.match(line):
            errors.append(f"cost line must say measured or estimated first in parentheses: {line}")
        elif line.startswith("- "):
            errors.append(f"unrecognized cost line: {line}")
    if not found and not errors:
        errors.append("Measured cost has no '- <number> <unit> (measured|estimated, <basis>)' line")
    return errors


def _check_cost(sections: dict[str, list[str]]) -> tuple[list[str], bool]:
    if "Measured cost" not in sections:
        return ["missing section: ## Measured cost"], False
    lines = _nonblank(sections["Measured cost"])
    bullets = _asterisk_errors(lines)
    unmeasured = any(_COST_UNMEASURED.match(line) for line in lines)
    if unmeasured:
        return [*bullets, *_check_unmeasured_cost(lines)], True
    return [*bullets, *_check_measured_cost(lines)], False


def _parse_counts(lines: list[str]) -> tuple[dict[str, str], list[str]]:
    """Split evidence lines into the count keys and the rest.

    ``total_runs`` is the canonical key that new filings write. A
    ``completed_runs`` line is a read alias for it, used only when the body has
    no ``total_runs`` line.

    Returns:
        The count keys with their raw values, and the other evidence lines.
    """
    counts: dict[str, str] = {}
    others: list[str] = []
    for line in lines:
        match = _COUNT_LINE.match(line)
        if match:
            counts.setdefault(match.group(1), match.group(2))
        else:
            others.append(line)
    if "total_runs" not in counts and "completed_runs" in counts:
        counts["total_runs"] = counts["completed_runs"]
    counts.pop("completed_runs", None)
    return counts, others


def _rate_errors(failed: int, total: int, rate: str) -> list[str]:
    match = _RATE.match(rate)
    if not match:
        return ["failure_rate must look like '<failed>/<total> (<pct>%)'"]
    pct_text = match.group(3)
    try:
        # CPython raises ValueError for a number past its digit limit, even after _RATE matched.
        rate_failed, rate_total, pct = int(match.group(1)), int(match.group(2)), Fraction(pct_text)
    except ValueError:
        return ["failure_rate holds a number too large to read"]
    if (rate_failed, rate_total) != (failed, total):
        mismatch = f"failure_rate {rate_failed}/{rate_total} does not match "
        return [mismatch + f"failed_runs {failed} and total_runs {total}"]
    exact = Fraction(100 * failed, total)
    limit = _ROUND_TENTH if "." in pct_text else _ROUND_HALF
    if abs(pct - exact) > limit:
        return [f"failure_rate pct {pct_text} is not round(100*{failed}/{total})"]
    return []


def _check_numeric_counts(counts: dict[str, str]) -> list[str]:
    if not all(_DIGITS.fullmatch(counts[name]) for name in ("failed_runs", "total_runs")):
        return [
            "failed_runs and total_runs must be integers in plain digits, or all three unmeasured"
        ]
    try:
        failed, total = int(counts["failed_runs"]), int(counts["total_runs"])
    except ValueError:
        # CPython raises ValueError for a number past its digit limit.
        return ["failed_runs and total_runs must be integers small enough to read"]
    if total <= 0:
        return ["total_runs must be greater than 0"]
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


def _check_evidence(sections: dict[str, list[str]], *, cost_unmeasured: bool) -> list[str]:
    if "Evidence" not in sections:
        return ["missing section: ## Evidence"]
    lines = _nonblank(sections["Evidence"])
    counts, others = _parse_counts(lines)
    errors = [
        *_asterisk_errors(lines),
        *_repeated_counts(lines),
        *_check_counts(counts, cost_unmeasured=cost_unmeasured),
    ]
    if not any(_REFERENCE.search(line) for line in others):
        errors.append(
            "Evidence needs at least one more line with a trace id, run URL, issue number, or link"
        )
    return errors


def _check_root_cause(sections: dict[str, list[str]]) -> list[str]:
    if "Suspected root cause" not in sections:
        return ["missing section: ## Suspected root cause"]
    if not _nonblank(sections["Suspected root cause"]):
        return ["## Suspected root cause is empty"]
    return []


def _target_of(line: str) -> str | None:
    # The fix target a line names, with an optional list bullet, or None for any other line.
    text = re.sub(r"^[-*]\s+", "", line)
    return next((t for t in FIX_TARGETS if text.startswith(f"{t}: ")), None)


def _check_fix_target(sections: dict[str, list[str]]) -> list[str]:
    if "Fix target" not in sections:
        return ["missing section: ## Fix target"]
    lines = _nonblank(sections["Fix target"])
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


def validate(body: str) -> Result:
    """Check ``body`` against schema v1 and the native-state rule.

    Returns:
        The verdict, every error found, the unmeasured flag, and the required labels.
    """
    body = body.replace("\r\n", "\n").replace("\r", "\n")
    sections = _split_sections(body)
    cost_errors, unmeasured = _check_cost(sections)
    errors = [
        *_check_header(body),
        *cost_errors,
        *_check_evidence(sections, cost_unmeasured=unmeasured),
        *_check_root_cause(sections),
        *_check_fix_target(sections),
        *_check_native_state(body),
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
