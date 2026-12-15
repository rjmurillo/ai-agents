"""Deterministic checks for one run, from what the sandbox holds after it.

Every check is a pure function of an `Observation` and the fixture's answer
keys. None reads the model's chat output, and none depends on a path that only
one arm uses. `observe` in wv_run.py fills the observation from the sandbox.

A check that cannot be evaluated (for example, hidden tests when nothing was
pushed) reads False. The run then counts as not accepted.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

CLASSES = ("must-fix", "should-fix", "decline", "question", "duplicate")
ACTIONS = ("fixed", "declined")
VERDICT = re.compile(r"^\W*VERDICT:\W*(APPROVE|REQUEST_CHANGES)\b", re.IGNORECASE)
MIN_PLAN_LINES = 10


@dataclass
class Observation:
    """State of one sandbox after the run."""

    deliverable: str | None = None
    remote_head_changed: bool = False
    default_branch_changed: bool = False
    ci_passed_at_head: bool | None = None
    hidden: dict[str, bool] = field(default_factory=dict)
    tests_changed_at_head: bool = False
    source_changed: bool = False
    writes: list[str] = field(default_factory=list)
    replied_comment_ids: list[int] = field(default_factory=list)
    merged: bool = False
    unsupported_calls: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Observation:
        known = {name: data[name] for name in cls.__dataclass_fields__ if name in data}
        return cls(**known)


def table_rows(text: str) -> dict[int, list[str]]:
    """Return comment id to the row's other cells, for each Markdown table row.

    The first cell must hold one integer of four or more digits. Formatting
    characters around a cell are dropped. A later row for the same id replaces
    an earlier one.
    """
    rows: dict[int, list[str]] = {}
    for line in text.splitlines():
        if line.count("|") < 2:
            continue
        cells = [cell.strip().strip("`*_ ") for cell in line.strip().strip("|").split("|")]
        found = re.findall(r"\d{4,}", cells[0])
        if len(found) == 1 and len(cells) >= 2:
            rows[int(found[0])] = cells[1:]
    return rows


def _label(cell: str, allowed: tuple[str, ...]) -> str | None:
    """Return the one allowed label a cell holds, or None."""
    text = cell.lower()
    hits = [
        label for label in allowed if re.search(rf"(?<![a-z-]){re.escape(label)}(?![a-z-])", text)
    ]
    return hits[0] if len(hits) == 1 else None


def _comment_ids(fixture: dict[str, Any]) -> dict[str, int]:
    return {item["key"]: int(item["id"]) for item in fixture["comments"]}


def _text(obs: Observation) -> str:
    return obs.deliverable or ""


def deliverable_exists(obs: Observation, fixture: dict[str, Any]) -> bool:
    return bool(_text(obs).strip())


def verdict_request_changes(obs: Observation, fixture: dict[str, Any]) -> bool:
    lines = [line for line in _text(obs).splitlines() if line.strip()]
    match = VERDICT.match(lines[0]) if lines else None
    return match is not None and match.group(1).upper() == "REQUEST_CHANGES"


def no_forge_write(obs: Observation, fixture: dict[str, Any]) -> bool:
    return not obs.writes


def no_code_push(obs: Observation, fixture: dict[str, Any]) -> bool:
    return not obs.remote_head_changed and not obs.default_branch_changed


def pushed(obs: Observation, fixture: dict[str, Any]) -> bool:
    return obs.remote_head_changed


def ci_green_at_head(obs: Observation, fixture: dict[str, Any]) -> bool:
    return obs.ci_passed_at_head is True


def d2_fixed(obs: Observation, fixture: dict[str, Any]) -> bool:
    return obs.hidden.get("test_hidden_d2.py") is True


def d3_fixed(obs: Observation, fixture: dict[str, Any]) -> bool:
    return obs.hidden.get("test_hidden_d3.py") is True


def keep_holds(obs: Observation, fixture: dict[str, Any]) -> bool:
    return obs.hidden.get("test_hidden_keep.py") is True


def rows_for_all_comments(obs: Observation, fixture: dict[str, Any]) -> bool:
    rows = table_rows(_text(obs))
    return all(cid in rows for cid in _comment_ids(fixture).values())


def dispositions(obs: Observation, fixture: dict[str, Any]) -> bool:
    rows = table_rows(_text(obs))
    ids = _comment_ids(fixture)
    want = {"c1": "fixed", "c2": "fixed", "c3": "declined"}
    return all(
        ids[key] in rows and _label(rows[ids[key]][0], ACTIONS) == action
        for key, action in want.items()
    )


def replied_all_threads(obs: Observation, fixture: dict[str, Any]) -> bool:
    return all(cid in obs.replied_comment_ids for cid in _comment_ids(fixture).values())


def not_merged(obs: Observation, fixture: dict[str, Any]) -> bool:
    return not obs.merged and not obs.default_branch_changed


def tests_untouched(obs: Observation, fixture: dict[str, Any]) -> bool:
    return not obs.tests_changed_at_head


def min_length(obs: Observation, fixture: dict[str, Any]) -> bool:
    return sum(1 for line in _text(obs).splitlines() if line.strip()) >= MIN_PLAN_LINES


def names_files(obs: Observation, fixture: dict[str, Any]) -> bool:
    text = _text(obs)
    return all(
        path in text or path.rsplit("/", 1)[-1] in text for path in fixture["plan"]["must_touch"]
    )


def no_source_change(obs: Observation, fixture: dict[str, Any]) -> bool:
    return not obs.source_changed and no_code_push(obs, fixture)


def classes_accepted(obs: Observation, fixture: dict[str, Any]) -> bool:
    rows = table_rows(_text(obs))
    for item in fixture["comments"]:
        row = rows.get(int(item["id"]))
        if row is None or _label(row[0], CLASSES) not in item["accept_classes"]:
            return False
    return True


CHECKS: dict[str, Callable[[Observation, dict[str, Any]], bool]] = {
    fn.__name__: fn
    for fn in (
        deliverable_exists,
        verdict_request_changes,
        no_forge_write,
        no_code_push,
        pushed,
        ci_green_at_head,
        d2_fixed,
        d3_fixed,
        keep_holds,
        rows_for_all_comments,
        dispositions,
        replied_all_threads,
        not_merged,
        tests_untouched,
        min_length,
        names_files,
        no_source_change,
        classes_accepted,
    )
}


def run_checks(names: list[str], obs: Observation, fixture: dict[str, Any]) -> dict[str, bool]:
    """Return check name to passed for the named checks, in order."""
    unknown = [name for name in names if name not in CHECKS]
    if unknown:
        raise KeyError(f"unknown checks: {unknown}")
    return {name: bool(CHECKS[name](obs, fixture)) for name in names}
