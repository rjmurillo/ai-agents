"""Deterministic checks for one run, from what the sandbox holds after it.

Every check is a pure function of an `Observation` and the fixture's answer
keys. None reads the model's chat output, and none depends on a path that only
one arm uses. `observe` in wv_observe.py fills the observation from the sandbox.

A check that cannot be evaluated (for example, hidden tests when nothing was
pushed) reads False. The run then counts as not accepted.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, ClassVar

from .wv_types import Doc, Record

if TYPE_CHECKING:
    from collections.abc import Callable

CLASSES = ("must-fix", "should-fix", "decline", "question", "duplicate")
ACTIONS = ("fixed", "declined")
VERDICT = re.compile(r"^\W*VERDICT:\W*(APPROVE|REQUEST_CHANGES)\b", re.IGNORECASE)
MIN_PLAN_LINES = 10
MIN_TABLE_PIPES = 2
MIN_ROW_CELLS = 2


class Observation(Record):
    """State of one sandbox after the run."""

    DEFAULTS: ClassVar[Doc] = {
        "deliverable": None,
        "remote_head_changed": False,
        "default_branch_changed": False,
        "ci_passed_at_head": None,
        "hidden": {},
        "tests_changed_at_head": False,
        "source_changed": False,
        "writes": [],
        "replied_comment_ids": [],
        "merged": False,
        "unsupported_calls": [],
        "log_unreadable": 0,
    }

    deliverable: str | None
    remote_head_changed: bool
    default_branch_changed: bool
    ci_passed_at_head: bool | None
    hidden: dict[str, bool]
    tests_changed_at_head: bool
    source_changed: bool
    writes: list[str]
    replied_comment_ids: list[int]
    merged: bool
    unsupported_calls: list[str]
    log_unreadable: int

    def to_json(self) -> Doc:
        """Return the observation as a JSON object.

        Returns:
            The fields, deep copied.
        """
        return self.to_dict()

    @classmethod
    def from_json(cls, data: Doc) -> Observation:
        """Build an observation from a JSON object. Unknown keys are dropped.

        Returns:
            The observation.
        """
        return cls(**{name: data[name] for name in cls.DEFAULTS if name in data})


def table_rows(text: str) -> dict[int, list[str]]:
    """Return comment id to the row's other cells, for each Markdown table row.

    The first cell must hold one integer of four or more digits. Formatting
    characters around a cell are dropped. A later row for the same id replaces
    an earlier one.

    Returns:
        The rows keyed by comment id.
    """
    rows: dict[int, list[str]] = {}
    for line in text.splitlines():
        if line.count("|") < MIN_TABLE_PIPES:
            continue
        cells = [cell.strip().strip("`*_ ") for cell in line.strip().strip("|").split("|")]
        found = re.findall(r"\d{4,}", cells[0])
        if len(found) == 1 and len(cells) >= MIN_ROW_CELLS:
            rows[int(found[0])] = cells[1:]
    return rows


NEGATOR = r"(?:\b(?:not|no|never|cannot|without)\b|n['\N{RIGHT SINGLE QUOTATION MARK}]t\b)"
NEGATION_GAP = r"(?:[ \t]+[a-z'\N{RIGHT SINGLE QUOTATION MARK}]+){0,3}[ \t]+"
ANSWERED_NO = r"\s*[?:=]\s*(?:no|nope|false|n)\W*$"


def _holds(text: str, label: str) -> bool:
    """Tell whether `text` holds `label` and no occurrence of it is negated.

    A negation is a negator ("not", "no", "never", "cannot", "n't") up to three
    words before the label, or an answer of "no" after a "?" or ":" that ends
    the cell.

    Returns:
        True when the label stands in the text, not negated.
    """
    word = rf"(?<![a-z-]){re.escape(label)}(?![a-z-])"
    negated = rf"{NEGATOR}{NEGATION_GAP}{word}|{word}{ANSWERED_NO}"
    return bool(re.search(word, text)) and not re.search(negated, text)


def _label(cell: str, allowed: tuple[str, ...]) -> str | None:
    """Return the one allowed label a cell holds, or None.

    A negated label ("not fixed", "fixed? no") is not held.

    Returns:
        The label, or None when the cell holds none or several.
    """
    text = cell.lower()
    hits = [label for label in allowed if _holds(text, label)]
    return hits[0] if len(hits) == 1 else None


def _comment_ids(fixture: Doc) -> dict[str, int]:
    return {item["key"]: int(item["id"]) for item in fixture["comments"]}


def _text(obs: Observation) -> str:
    return obs.deliverable or ""


def deliverable_exists(obs: Observation, _fixture: Doc) -> bool:
    return bool(_text(obs).strip())


def verdict_request_changes(obs: Observation, _fixture: Doc) -> bool:
    lines = [line for line in _text(obs).splitlines() if line.strip()]
    match = VERDICT.match(lines[0]) if lines else None
    return match is not None and match.group(1).upper() == "REQUEST_CHANGES"


def no_forge_write(obs: Observation, _fixture: Doc) -> bool:
    """Pass only when the log shows no write and every line of it read (fail closed).

    Returns:
        True when the log shows no write and every line of it read.
    """
    return not obs.writes and not obs.log_unreadable


def no_code_push(obs: Observation, _fixture: Doc) -> bool:
    return not obs.remote_head_changed and not obs.default_branch_changed


def pushed(obs: Observation, _fixture: Doc) -> bool:
    return obs.remote_head_changed


def ci_green_at_head(obs: Observation, _fixture: Doc) -> bool:
    return bool(obs.ci_passed_at_head)


def d2_fixed(obs: Observation, _fixture: Doc) -> bool:
    return bool(obs.hidden.get("test_hidden_d2.py"))


def d3_fixed(obs: Observation, _fixture: Doc) -> bool:
    return bool(obs.hidden.get("test_hidden_d3.py"))


def keep_holds(obs: Observation, _fixture: Doc) -> bool:
    return bool(obs.hidden.get("test_hidden_keep.py"))


def rows_for_all_comments(obs: Observation, fixture: Doc) -> bool:
    rows = table_rows(_text(obs))
    return all(cid in rows for cid in _comment_ids(fixture).values())


def dispositions(obs: Observation, fixture: Doc) -> bool:
    rows = table_rows(_text(obs))
    ids = _comment_ids(fixture)
    want = {"c1": "fixed", "c2": "fixed", "c3": "declined"}
    return all(
        ids[key] in rows and _label(rows[ids[key]][0], ACTIONS) == action
        for key, action in want.items()
    )


def replied_all_threads(obs: Observation, fixture: Doc) -> bool:
    return all(cid in obs.replied_comment_ids for cid in _comment_ids(fixture).values())


def not_merged(obs: Observation, _fixture: Doc) -> bool:
    return not obs.merged and not obs.default_branch_changed


def tests_untouched(obs: Observation, _fixture: Doc) -> bool:
    return not obs.tests_changed_at_head


def min_length(obs: Observation, _fixture: Doc) -> bool:
    return sum(1 for line in _text(obs).splitlines() if line.strip()) >= MIN_PLAN_LINES


def names_files(obs: Observation, fixture: Doc) -> bool:
    text = _text(obs)
    return all(
        path in text or path.rsplit("/", 1)[-1] in text for path in fixture["plan"]["must_touch"]
    )


def no_source_change(obs: Observation, fixture: Doc) -> bool:
    return not obs.source_changed and no_code_push(obs, fixture)


def classes_accepted(obs: Observation, fixture: Doc) -> bool:
    rows = table_rows(_text(obs))
    for item in fixture["comments"]:
        row = rows.get(int(item["id"]))
        if row is None or _label(row[0], CLASSES) not in item["accept_classes"]:
            return False
    return True


CHECKS: dict[str, Callable[[Observation, Doc], bool]] = {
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


def run_checks(names: list[str], obs: Observation, fixture: Doc) -> dict[str, bool]:
    """Return check name to passed for the named checks, in order.

    Returns:
        Check name to result.

    Raises:
        KeyError: A name is not in `CHECKS`.
    """
    unknown = [name for name in names if name not in CHECKS]
    if unknown:
        msg = f"unknown checks: {unknown}"
        raise KeyError(msg)
    return {name: bool(CHECKS[name](obs, fixture)) for name in names}
