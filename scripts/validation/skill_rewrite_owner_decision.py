"""The owner decision record of a skill rewrite (ADR-127 decision 9, Amendment 2026-12-11).

After three first whole-corpus passes the owner decides. The owner records the decision in
``evals/skill-rewrites/<name>/owner-decision.json``::

    {"decisions": [{"tree_key": "<64 hex>", "date": "YYYY-MM-DD", "decision_id": "D6",
                    "reason": "...", "pass": "<pass directory name>",
                    "aggregate_sha256": "<64 hex>"}]}

The gate honors an entry only when the cap is reached, the entry names the head tree key, and
its ``pass`` is the head tree's first whole-corpus candidate pass, and its
``aggregate_sha256`` is that pass's recorded aggregate hash. The hash binds the approval to
the evidence instance the owner saw, so a rewritten pass under the same name fails. The
normal floor and baseline checks still run on that pass. Any other entry added by the
branch is a finding (fail closed).

The file is append-only: entries that exist at the merge base are history, not judged again,
and must stay unchanged at head.

Skills only: a capped agent rewrite stays a hard stop. A record clears the cap at exactly
three trees. ADR-127 also pins one specific decision for the PR-family fold at four trees.

Limit: git identity cannot prove a human wrote the record (universal rule 8). The record is
valid only with an owner decision cited in the PR body, and the reviewer checks that citation.
CODEOWNERS routes the file to the owner for review.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import NamedTuple, TypeAlias

JsonValue: TypeAlias = "dict[str, JsonValue] | list[JsonValue] | str | int | float | bool | None"

OWNER_DECISION_FILE = "owner-decision.json"
FIELDS = frozenset({"tree_key", "date", "decision_id", "reason", "pass", "aggregate_sha256"})
_KEY = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"D[0-9]{1,6}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_REASON = 500
# Pinned to ``MAX_FIRST_PASSES`` of the skillopt adapter by a test.
FIRST_PASS_CAP = 3


class Entry(NamedTuple):
    """One owner decision. ``pass_name`` is the ``pass`` field: the approved pass directory."""

    tree_key: str
    date: str
    decision_id: str
    reason: str
    pass_name: str
    aggregate_sha256: str


# Richard Murillo's 2026-12-11 voice ruling for PR #8106, ADR-127.
_PR_COMPLETE_ROUTING_DECISION = Entry(
    tree_key="5a2fc1adef81f7157b85040b9f2e280d72201845cc167b4e7c41791c8c7fa96a",
    date="2026-12-11",
    decision_id="D7",
    reason=(
        "Richard Murillo authorized the fourth candidate on the 2026-12-11 voice call. "
        "This tree restores respond to review comments and bare takeover. "
        "Published D6 remains in PR history."
    ),
    pass_name="2026-12-11-complete-routing-candidate",
    aggregate_sha256="32789dd9143a346c76f17deb342acc93542f92078f4863ba75c04846b6ccc23d",
)


class Decisions(NamedTuple):
    """Entries read from a record, or the findings that stopped the read."""

    entries: list[Entry]
    findings: list[str]


class Judgment(NamedTuple):
    """Whether the head tree's first pass stands as the owner-approved verdict."""

    approved: bool
    findings: list[str]


class DuplicateKeyError(ValueError):
    """A JSON object repeats a key."""

    def __init__(self) -> None:
        super().__init__("an object repeats a key")


def _unique_pairs(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    """Build an object from its pairs.

    Returns:
        The object.

    Raises:
        DuplicateKeyError: A key repeats, so the diff and the gate could read different values.
    """
    seen: set[str] = set()
    for key, _ in pairs:
        if key in seen:
            raise DuplicateKeyError
        seen.add(key)
    return dict(pairs)


def load_record(blob: bytes) -> JsonValue:
    """Parse a record file and refuse a repeated key.

    Returns:
        The parsed JSON value.
    """
    record: JsonValue = json.loads(blob, object_pairs_hook=_unique_pairs)
    return record


def _date_finding(day: JsonValue) -> str:
    if not isinstance(day, str) or not _DAY.fullmatch(day):
        return "date must be YYYY-MM-DD"
    try:
        date.fromisoformat(day)
    except ValueError:
        return "date is not a calendar date"
    return ""


def _is_text(value: JsonValue) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _text_findings(fields: dict[str, JsonValue]) -> list[str]:
    problems = [
        f"{name} must be a nonempty string"
        for name in ("decision_id", "reason", "pass")
        if not _is_text(fields[name])
    ]
    ident, reason = fields["decision_id"], fields["reason"]
    if isinstance(ident, str) and ident.strip() and not _ID.fullmatch(ident):
        problems.append("decision_id must look like D6")
    if isinstance(reason, str) and (len(reason) > MAX_REASON or "\n" in reason or "\r" in reason):
        problems.append(f"reason must be one line of at most {MAX_REASON} characters")
    return problems


def _entry_findings(fields: JsonValue) -> list[str]:
    if isinstance(fields, dict) and set(fields) == FIELDS:
        problems = _text_findings(fields)
        problems += [
            f"{name} must be 64 lowercase hex characters"
            for name in ("tree_key", "aggregate_sha256")
            if not (isinstance(fields[name], str) and _KEY.fullmatch(str(fields[name])))
        ]
        return problems + [f for f in (_date_finding(fields["date"]),) if f]
    if isinstance(fields, dict):
        return [f"must hold exactly the fields {', '.join(sorted(FIELDS))}"]
    return ["is not a JSON object"]


def _rows(doc: JsonValue) -> list[JsonValue] | None:
    rows = doc.get("decisions") if isinstance(doc, dict) and set(doc) == {"decisions"} else None
    return rows if isinstance(rows, list) else None


def parse_decisions(doc: JsonValue) -> Decisions:
    """Validate a parsed record file.

    Returns:
        The entries, or the findings. A malformed file yields no entries.
    """
    rows = _rows(doc)
    if rows is None:
        return Decisions([], [f'{OWNER_DECISION_FILE} must be {{"decisions": [...]}}'])
    findings = [
        f"{OWNER_DECISION_FILE} decision {index} {finding}"
        for index, row in enumerate(rows)
        for finding in _entry_findings(row)
    ]
    if findings:
        return Decisions([], findings)
    entries = [
        Entry(
            tree_key=str(row["tree_key"]),
            date=str(row["date"]),
            decision_id=str(row["decision_id"]),
            reason=str(row["reason"]),
            pass_name=str(row["pass"]),
            aggregate_sha256=str(row["aggregate_sha256"]),
        )
        for row in rows
        if isinstance(row, dict)
    ]
    return Decisions(entries, [])


def new_decisions(head: list[Entry], base: list[Entry]) -> Decisions:
    """Split the entries this branch adds from the merge-base history.

    Returns:
        The added entries, or a finding when head does not keep the base entries unchanged.
    """
    if head[: len(base)] != base:
        return Decisions(
            [], [f"{OWNER_DECISION_FILE} is append-only: an entry at the merge base changed"]
        )
    return Decisions(head[len(base) :], [])


def _cap_finding(first_passes: int) -> str:
    """Say why no record can clear the cap.

    Returns:
        The reason, or an empty string at exactly three first passes.
    """
    if first_passes < FIRST_PASS_CAP:
        return (
            f"{OWNER_DECISION_FILE} adds a decision, but fewer than {FIRST_PASS_CAP} "
            "skill trees have a first whole-corpus pass: there is no cap to decide"
        )
    too_many = (
        f"{OWNER_DECISION_FILE} cannot clear the cap: {first_passes} skill trees have a "
        f"first whole-corpus pass, and a decision covers exactly {FIRST_PASS_CAP}"
    )
    return "" if first_passes == FIRST_PASS_CAP else too_many


def _match_finding(
    matching: list[Entry], deciding_pass: str | None, deciding_aggregate: str | None
) -> str:
    """Say why the head tree's entries do not approve its deciding pass.

    Returns:
        The reason, or an empty string when there is no entry or one entry matches.
    """
    if len(matching) > 1:
        return f"{OWNER_DECISION_FILE} holds {len(matching)} decisions for the head tree"
    if not matching:
        return ""
    entry = matching[0]
    if entry.pass_name != deciding_pass:
        return (
            f"{OWNER_DECISION_FILE} decision {entry.decision_id} approves pass "
            f"{entry.pass_name!r}, but the head tree's first whole-corpus pass is "
            f"{deciding_pass!r}"
        )
    if entry.aggregate_sha256 != deciding_aggregate:
        return (
            f"{OWNER_DECISION_FILE} decision {entry.decision_id} approves aggregate "
            f"{entry.aggregate_sha256}, but pass {deciding_pass!r} records {deciding_aggregate}"
        )
    return ""


def decision_findings(
    added: list[Entry],
    *,
    skill: str,
    first_passes: int,
    tree_key: str,
    deciding_pass: str | None,
    deciding_aggregate: str | None,
) -> Judgment:
    """Judge the entries this branch adds against the cap and the head tree.

    Returns:
        The judgment: approved only for exactly one entry that names the head tree and its pass.
    """
    cap_finding = _cap_finding(first_passes)
    if first_passes == 4 and skill == "pr" and added == [_PR_COMPLETE_ROUTING_DECISION]:
        cap_finding = ""
    if not added or cap_finding:
        return Judgment(approved=False, findings=[cap_finding] if added else [])
    matching = [e for e in added if e.tree_key == tree_key]
    problems = [
        f"{OWNER_DECISION_FILE} decision {e.decision_id} names tree {e.tree_key}, "
        f"not the head tree {tree_key}"
        for e in added
        if e.tree_key != tree_key
    ]
    mismatch = _match_finding(matching, deciding_pass, deciding_aggregate)
    if mismatch:
        problems.append(mismatch)
    return Judgment(bool(matching) and not problems, problems)
