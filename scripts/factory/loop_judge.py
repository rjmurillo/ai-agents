"""Read an issue the friction judge filed: a ``## Measured cost`` section and an Evidence list.

``friction_schema`` of the friction skill parses the body: the filing gate reads issues
through the same module, so both see one text. The unit lists live in
``config.judge_format`` in the blueprint. This module only extracts values; the queue
validates the result against its finding schema.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import TYPE_CHECKING, NamedTuple

from src.claude.skills.friction.scripts import friction_schema as schema

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_config import JudgeFormat
    from scripts.factory.loop_core import JsonObject

MAX_PROBLEM_TEXT = 40
JUDGE_SOURCE = "judge"

_CLASS_RE = re.compile(r"^Friction class:\s*`([^`]+)`", re.MULTILINE)
_IDS_PREFIX = "- Record ids:"
_ID_RE = re.compile(r"`([^`]+)`")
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
    return schema.COST_SECTION in schema.sections(body)


def _cost(
    section: schema.Section, judge: JudgeFormat
) -> tuple[dict[str, float], list[str], list[str], str]:
    known = {*judge["cost_units"], *judge["superseded_units"], *judge["metrics"]}
    rows = [
        (row.value, row.unit)
        for row in map(schema.cost_row, section.bullets)
        if row and (row.unit in known or schema.cost_number(row.value) is not None)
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
        if schema.cost_number(value) is None
    ]
    notes = [
        f"unknown cost unit {unit!r}" for _, unit in counted if unit not in judge["cost_units"]
    ]
    totals: defaultdict[str, float] = defaultdict(float)
    for value, unit in counted:
        number = schema.cost_number(value)
        if number is not None and unit in judge["cost_units"]:
            totals[judge["cost_units"][unit]] += number
    metric = next((judge["metrics"][unit] for _, unit in counted if unit in judge["metrics"]), "")
    return dict(totals), notes, problems, metric


def _count_texts(section: schema.Section, key: str) -> list[str]:
    """Read the value texts of one Evidence key, without a time window in parentheses.

    Returns:
        One text per line of that key. A line with no text before its parentheses is left out.
    """
    rows = [row for row in map(schema.count_row, section.bullets) if row and row.key == key]
    return [words[0] for row in rows if (words := row.value.partition("(")[0].split())]


def _run_count(section: schema.Section, keys: Sequence[str]) -> RunCount:
    key, texts = next(
        ((name, found) for name in keys if (found := _count_texts(section, name))), ("", [])
    )
    counts = {schema.whole_number(text) for text in texts}
    if len(counts) > 1:
        return RunCount(None, [f"{key}: {len(texts)} lines with different values, keep one"])
    problems = [
        f"{key}: {text[:MAX_PROBLEM_TEXT]!r} is not a whole number"
        for text in texts[:1]
        if None in counts
    ]
    return RunCount(next(iter(counts), None), problems)


def _evidence(section: schema.Section) -> list[str]:
    bullets = [line for line in section.bullets if line.startswith("- ")]
    ids = [
        item for line in bullets if line.startswith(_IDS_PREFIX) for item in _ID_RE.findall(line)
    ]
    return [*ids, *(line[2:].strip() for line in bullets if not line.startswith(_IDS_PREFIX))]


def _root_cause(section: schema.Section) -> str:
    text = "\n".join(section.lines)
    footer = _FOOTER_RE.search(text)
    return (text[: footer.start()] if footer else text).strip()


def parse_judge_body(body: str, judge: JudgeFormat) -> JudgeParse:
    """Extract the finding fields from a judge-filed issue.

    Args:
        body: The issue body.
        judge: ``config.judge_format``.

    Returns:
        The finding fields, notes for unknown cost units (not counted, not fatal), and
        problems for values that cannot be read (fatal).
    """
    sections = schema.sections(body)
    cost_section = sections.get(schema.COST_SECTION, schema.NO_SECTION)
    cost, notes, cost_problems, metric = _cost(cost_section, judge)
    evidence = sections.get(schema.EVIDENCE_SECTION, schema.NO_SECTION)
    runs = _run_count(evidence, judge["failed_runs_keys"])
    total = _run_count(evidence, judge["total_runs_keys"])
    class_match = _CLASS_RE.search(schema.unfenced(body))
    data: JsonObject = {
        "friction_class": class_match[1] if class_match else "",
        "metric": metric,
        "cost": dict(cost),
        "evidence": list(_evidence(evidence)),
        "suspected_root_cause": _root_cause(
            sections.get(schema.ROOT_CAUSE_SECTION, schema.NO_SECTION)
        ),
    }
    counts = {"failed_runs": runs.runs, "total_runs": total.runs}
    data.update({key: value for key, value in counts.items() if value is not None})
    return JudgeParse(data, notes, [*cost_problems, *runs.problems, *total.problems])
