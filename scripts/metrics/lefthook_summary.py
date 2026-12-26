"""Parse lefthook's own per-job summary block (REQ-027 T1).

lefthook 2.1.12 prints a plain-text summary at the end of a hook run, for
example::

    summary: (done in 0.19 seconds)
    (checkmark) security-suppressions-staged (0.19 seconds)

``--colors off`` does not strip every escape sequence: a divider line above
the summary still carries a truecolor SGR sequence
(``\x1b[38;2;56;56;56m``), so every line is stripped of ANSI escapes before
parsing. This module reads only a job's name, duration, and pass/fail
status. It never infers scheduling (which jobs overlapped, which were
piped) from the summary's arithmetic (ci-scripts.md MUST-17). Callers that
need scheduling read it from ``lefthook.yml`` via
``scripts.ci.lefthook_budget_model``.

Verified this session against lefthook 2.1.12, two independent real runs,
not taken from documentation: ``lefthook run pre-merge-commit --no-tty
--colors off --force --no-stage-fixed`` against this repository's own
``lefthook.yml`` printed ``✓ security-suppressions-staged (0.20
seconds)`` (pass, exit 0); a disposable throwaway repo with a two-job
``pre-commit`` (one ``exit 0``, one ``exit 1``) printed ``✓ good-job``
and ``✗ bad-job`` (exit 1). U+2714 U+FE0F ("heavy check mark" plus the
emoji-style variation selector), used in an earlier draft of this module on
the strength of an unverified claim, was not reproduced in either capture.
Classification therefore reads the base codepoint rather than the exact
string, so a bare U+2713 or U+2714 (with or without the variation selector)
or U+2705 all read as pass, and U+2717, U+2716, U+2718, or U+274C all read
as fail; anything else is "unknown". Keeping every plausible synonym rather
than only the two measured codepoints is deliberate: a future lefthook
version or a differently-configured terminal could render a different
member of the same glyph family, and ``classify_marker`` returning
"unknown" for that case is surfaced (never silently absorbed) by the
per-run ``unknown_status_count`` in ``gate_latency.HookRun``. The raw
marker string is kept on every sample regardless of classification, so a
reader can see exactly what lefthook printed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")
# Up to 2.2: "summary: (done in <n> seconds)", then "<marker> <name> (<n> seconds)".
_SUMMARY_LINE_RE = re.compile(
    r"^summary:\s+\(done in (?P<duration>(?P<s>[0-9.]+)\s+seconds?)\)\s*$"
)
_JOB_LINE_RE = re.compile(
    r"^(?P<indent>\s*)(?P<marker>\S+)\s+(?P<name>.+?)\s+"
    r"\((?P<duration>(?P<s>[0-9.]+)\s+seconds?)\)\s*$"
)
# From 2.3: a totals line, then "  <marker> <name>  <dot> <duration>[ <dot> <reason>]".
# Lefthook prints a duration in one of these three forms only.
# tests/test_lefthook_runner_real_binary.py runs both against the pinned binary.
_DURATION = r"(?P<duration><1ms|(?P<ms>\d+)ms|(?P<s>\d+\.\d+)s)"
_TOTALS_LINE_RE = re.compile(
    r"^[\u2713\u2717\u25cb] \d+ (?:failed|passed|skipped)(?: \u00b7 \d+ (?:passed|skipped))*"
    rf"(?: \u00b7 {_DURATION})?\s*$"
)
_ROW_RE = re.compile(
    r"^ {2}(?P<indent>(?: {2})*)(?P<marker>[\u2713\u2717\u25cb]) (?P<name>\S.*?)"
    rf"(?: +\u00b7 (?:{_DURATION}(?=\s|$))?.*)?$"
)

_PASS_BASE_MARKERS = frozenset({"✓", "✔", "✅"})
_FAIL_BASE_MARKERS = frozenset({"✗", "✖", "✘", "❌"})


@dataclass(frozen=True, slots=True)
class JobSample:
    """One job's duration as lefthook reported it inside one hook run (REQ-027 O2).

    ``depth`` is the summary line's leading-whitespace length: lefthook
    indents a group's member rows under the group's own row, so a group
    total and its member jobs both appear in the parsed sample list, and
    ``depth`` is how a reader tells them apart (ci-scripts.md MUST-17: this
    module records depth, it never uses it to infer scheduling).
    """

    name: str
    seconds: float
    status: str
    marker: str
    depth: int
    is_group: bool = False


def classify_marker(marker: str) -> str:
    """Classify a summary line's status marker as pass, fail, or unknown.

    Reads the base codepoint, ignoring a trailing variation selector
    (U+FE0F), so ``"✓"`` (captured, this repository's own
    pre-merge-commit run) and ``"✔"`` or ``"✔️"``
    (undocumented here, but a plausible variant on another lefthook build
    or terminal) all read as pass instead of only one exact string.
    """
    base = marker[0] if marker else ""
    if base in _PASS_BASE_MARKERS:
        return "pass"
    if base in _FAIL_BASE_MARKERS:
        return "fail"
    return "unknown"


def _seconds(match: re.Match[str]) -> float | None:
    """Read the duration of a matched line.

    Returns:
        The seconds, 0.0 for ``<1ms``, or None when the line gives no duration.
    """
    parts = match.groupdict()
    if parts["duration"] is None:
        return None
    if parts.get("ms"):
        return int(parts["ms"]) / 1000
    return float(parts["s"] or 0)


def _read_rows(lines: list[str], pattern: re.Pattern[str]) -> list[JobSample]:
    """Read job rows up to the first line that is not one.

    A row with no duration is a job that never ran, so it gives no sample.

    Lefthook prints a group's own row above its members. Up to 2.3.1 that row's
    duration is the sum of its members, so a parallel group can report more than
    the whole hook took. From 2.3.2 it is the time the group ran (upstream
    evilmartians/lefthook#1700). ``is_group`` is set here because the ordering
    is gone once the samples are folded.

    Returns:
        One sample per job or group that ran, in the printed order.
    """
    samples: list[JobSample] = []
    for line in filter(str.strip, lines):
        row = pattern.match(line)
        if row is None:
            break
        seconds = _seconds(row)
        if seconds is not None:
            marker = row["marker"]
            status = classify_marker(marker)
            samples.append(JobSample(row["name"], seconds, status, marker, len(row["indent"])))
    next_depths = [*(sample.depth for sample in samples[1:]), 0]
    return [
        replace(sample, is_group=next_depth > sample.depth)
        for sample, next_depth in zip(samples, next_depths, strict=False)
    ]


def parse_summary(stdout: str) -> tuple[list[JobSample], float | None]:
    """Parse lefthook's summary block out of a hook run's raw stdout.

    Returns ``([], None)`` when the (ANSI-stripped) text has neither a
    ``summary:`` line (up to 2.2) nor a totals line (from 2.3). A malformed or
    absent summary never raises: it yields zero samples, so the caller's own
    ``jobs_parsed`` count exposes the gap instead of the sampler crashing
    mid-run.
    """
    lines = _ANSI_ESCAPE_RE.sub("", stdout).splitlines()
    for index, line in enumerate(lines):
        if summary := _SUMMARY_LINE_RE.match(line):
            return _read_rows(lines[index + 1 :], _JOB_LINE_RE), _seconds(summary)
    # A job can print a line that looks like a totals line, so the last one wins.
    for index in reversed(range(len(lines))):
        if totals := _TOTALS_LINE_RE.match(lines[index]):
            return _read_rows(lines[index + 1 :], _ROW_RE), _seconds(totals)
    return [], None
