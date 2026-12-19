"""Read an issue the friction judge filed: a ``## Measured cost`` section and an Evidence list.

The unit lists live in ``config.judge_format`` in the blueprint. This module only
extracts values; the queue validates the result against its finding schema.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_config import JudgeFormat
    from scripts.factory.loop_core import JsonObject

MAX_PROBLEM_TEXT = 40
JUDGE_SOURCE = "judge"

_CLASS_RE = re.compile(r"^Friction class:\s*`([^`]+)`", re.MULTILINE)
_SECTION_RE = re.compile(r"^## (.+?)\s*$", re.MULTILINE)
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}(?=[^`]*$)|~{3,})")
_FENCE_CLOSE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*\r?\n?$")
_COST_LINE_RE = re.compile(r"^- (\S+) (\w+)", re.MULTILINE)
_EVIDENCE_LINE_RE = re.compile(r"^- (\w+): ([^\s(]+)", re.MULTILINE)
_IDS_LINE_RE = re.compile(r"^- Record ids:(.*)$", re.MULTILINE)
_ID_RE = re.compile(r"`([^`]+)`")
_DECIMAL_RE = re.compile(r"\d[\d,]{0,40}(?:\.\d{1,40})?")
_WHOLE_RE = re.compile(r"\d[\d,]{0,24}")
_FOOTER_RE = re.compile(r"^Filed by the friction judge", re.MULTILINE)


class RunCount(NamedTuple):
    runs: int | None
    problems: list[str]


class JudgeParse(NamedTuple):
    data: JsonObject
    notes: list[str]
    problems: list[str]


def is_judge_body(body: str) -> bool:
    """Say whether a body has the judge's ``## Measured cost`` section.

    Args:
        body: The issue body.

    Returns:
        True when the section heading is present.
    """
    return "Measured cost" in _sections(body)


def _sections(body: str) -> dict[str, str]:
    heads = list(_SECTION_RE.finditer(body))
    starts = [*(head.start() for head in heads), len(body)]
    return {head[1]: body[head.end() : starts[index + 1]] for index, head in enumerate(heads)}


def _closes(line: str, opener: str) -> bool:
    match = _FENCE_CLOSE_RE.match(line)
    if match is None:
        return False
    return match[1][0] == opener[0] and len(match[1]) >= len(opener)


def _without_fences(body: str) -> str:
    """Drop fenced code blocks, with CommonMark fence rules.

    A fence opens with three or more backticks or tildes and closes with a line of the
    same character, at least as long, and nothing else. An unclosed fence runs to the
    end of the body.

    Returns:
        The body without its fenced blocks, fence lines included.
    """
    kept: list[str] = []
    opener = ""
    for line in body.splitlines(keepends=True):
        if opener:
            opener = "" if _closes(line, opener) else opener
        elif match := _FENCE_OPEN_RE.match(line):
            opener = match[1]
        else:
            kept.append(line)
    return "".join(kept)


def measured_cost_section(body: str) -> str:
    """Read the ``## Measured cost`` section, leaving out fenced code blocks.

    Returns:
        The section text, or an empty string when the body has none.
    """
    return _sections(_without_fences(body)).get("Measured cost", "")


def _number(text: str) -> float | None:
    return float(text.replace(",", "")) if _DECIMAL_RE.fullmatch(text) else None


def _whole(text: str) -> int | None:
    return int(text.replace(",", "")) if _WHOLE_RE.fullmatch(text) else None


def _cost(section: str, judge: JudgeFormat) -> tuple[dict[str, float], list[str], list[str], str]:
    known = {*judge["cost_units"], *judge["superseded_units"], *judge["metrics"]}
    rows = [
        (value, unit)
        for value, unit in _COST_LINE_RE.findall(section)
        if unit in known or _DECIMAL_RE.fullmatch(value)
    ]
    units = {unit for _, unit in rows}
    counted = [
        (value, unit)
        for value, unit in rows
        if not units.intersection(judge["superseded_units"].get(unit) or [])
    ]
    problems = [
        f"cost {unit}: {value[:MAX_PROBLEM_TEXT]!r} is not a number"
        for value, unit in counted
        if _number(value) is None
    ]
    notes = [
        f"unknown cost unit {unit!r}" for _, unit in counted if unit not in judge["cost_units"]
    ]
    totals: defaultdict[str, float] = defaultdict(float)
    for value, unit in counted:
        number = _number(value)
        if number is not None and unit in judge["cost_units"]:
            totals[judge["cost_units"][unit]] += number
    metric = next((judge["metrics"][unit] for _, unit in counted if unit in judge["metrics"]), "")
    return dict(totals), notes, problems, metric


def _run_count(section: str, keys: Sequence[str]) -> RunCount:
    found = dict(_EVIDENCE_LINE_RE.findall(section))
    key = next((name for name in keys if name in found), None)
    if key is None:
        return RunCount(None, [])
    count = _whole(found[key])
    if count is None:
        return RunCount(None, [f"{key}: {found[key][:MAX_PROBLEM_TEXT]!r} is not a whole number"])
    return RunCount(count, [])


def _evidence(section: str) -> list[str]:
    ids = [item for line in _IDS_LINE_RE.findall(section) for item in _ID_RE.findall(line)]
    lines = [
        line[2:].strip()
        for line in section.splitlines()
        if line.startswith("- ") and not line.startswith("- Record ids:")
    ]
    return [*ids, *lines]


def _root_cause(section: str) -> str:
    footer = _FOOTER_RE.search(section)
    return (section[: footer.start()] if footer else section).strip()


def parse_judge_body(body: str, judge: JudgeFormat) -> JudgeParse:
    """Extract the finding fields from a judge-filed issue.

    Args:
        body: The issue body.
        judge: ``config.judge_format``.

    Returns:
        The finding fields, notes for unknown cost units (not counted, not fatal), and
        problems for values that cannot be read (fatal).
    """
    sections = _sections(body)
    cost, notes, cost_problems, metric = _cost(measured_cost_section(body), judge)
    evidence_text = sections.get("Evidence", "")
    runs = _run_count(evidence_text, judge["failed_runs_keys"])
    total = _run_count(evidence_text, judge["total_runs_keys"])
    class_match = _CLASS_RE.search(body)
    data: JsonObject = {
        "friction_class": class_match[1] if class_match else "",
        "metric": metric,
        "cost": dict(cost),
        "evidence": list(_evidence(evidence_text)),
        "suspected_root_cause": _root_cause(sections.get("Suspected root cause", "")),
    }
    counts = {"failed_runs": runs.runs, "total_runs": total.runs}
    data.update({key: value for key, value in counts.items() if value is not None})
    return JudgeParse(data, notes, [*cost_problems, *runs.problems, *total.problems])
