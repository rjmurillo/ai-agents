"""The owner decision record of a skill rewrite (ADR-127 decision 9, Amendment 2026-12-11).

After three first whole-corpus passes the owner decides. The owner records the decision in
``evals/skill-rewrites/<name>/owner-decision.json``::

    {"decisions": [{"tree_key": "<64 hex>", "date": "YYYY-MM-DD", "decision_id": "D6",
                    "reason": "...", "pass": "<pass directory name>"}]}

The gate honors an entry only when the cap is reached, the entry names the head tree key, and
its ``pass`` is the head tree's first whole-corpus candidate pass. The normal floor and baseline
checks still run on that pass. Any other entry added by the branch is a finding (fail closed).

The file is append-only: entries that exist at the merge base are history, not judged again,
and must stay unchanged at head.

Skills only: a capped agent rewrite stays a hard stop. A record clears the cap only when exactly
three trees have a first pass, so a fourth tree cannot reuse an approval.

Limit: git identity cannot prove a human wrote the record (universal rule 8). The record is
valid only with an owner decision cited in the PR body, and the reviewer checks that citation.
CODEOWNERS routes the file to the owner for review.
"""

from __future__ import annotations

import re
from datetime import date

OWNER_DECISION_FILE = "owner-decision.json"
FIELDS = frozenset({"tree_key", "date", "decision_id", "reason", "pass"})
_KEY = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"D[0-9]{1,6}")
MAX_REASON = 500
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_STRING_FIELDS = ("decision_id", "reason", "pass")


def _entry_findings(index: int, entry: object) -> list[str]:
    where = f"{OWNER_DECISION_FILE} decision {index}"
    if not isinstance(entry, dict):
        return [f"{where} is not a JSON object"]
    if set(entry) != FIELDS:
        return [f"{where} must hold exactly the fields {', '.join(sorted(FIELDS))}"]
    problems = []
    key = entry["tree_key"]
    if not (isinstance(key, str) and _KEY.fullmatch(key)):
        problems.append(f"{where} tree_key must be 64 lowercase hex characters")
    problems += [
        f"{where} {name} must be a nonempty string"
        for name in _STRING_FIELDS
        if not (isinstance(entry[name], str) and entry[name].strip())
    ]
    if isinstance(entry["decision_id"], str) and not _ID.fullmatch(entry["decision_id"]):
        problems.append(f"{where} decision_id must look like D6")
    reason = entry["reason"]
    if isinstance(reason, str) and (len(reason) > MAX_REASON or "\n" in reason or "\r" in reason):
        problems.append(f"{where} reason must be one line of at most {MAX_REASON} characters")
    day = entry["date"]
    if not isinstance(day, str) or not _DAY.fullmatch(day):
        problems.append(f"{where} date must be YYYY-MM-DD")
    else:
        try:
            date.fromisoformat(day)
        except ValueError:
            problems.append(f"{where} date is not a calendar date")
    return problems


def parse_decisions(doc: object) -> tuple[list[dict[str, str]], list[str]]:
    """Validate a parsed record file.

    Returns:
        The entries and the findings. A malformed file yields no entries.
    """
    if (
        not isinstance(doc, dict)
        or set(doc) != {"decisions"}
        or not isinstance(doc["decisions"], list)
    ):
        return [], [f'{OWNER_DECISION_FILE} must be {{"decisions": [...]}}']
    problems: list[str] = []
    for index, entry in enumerate(doc["decisions"]):
        problems += _entry_findings(index, entry)
    return ([] if problems else list(doc["decisions"])), problems


def new_decisions(
    head: list[dict[str, str]], base: list[dict[str, str]]
) -> tuple[list[dict[str, str]], list[str]]:
    """Split the entries this branch adds from the merge-base history.

    Returns:
        The added entries, and a finding when head does not keep the base entries unchanged.
    """
    if head[: len(base)] != base:
        return [], [f"{OWNER_DECISION_FILE} is append-only: an entry at the merge base changed"]
    return head[len(base) :], []


def decision_findings(
    added: list[dict[str, str]],
    *,
    first_passes: int,
    cap: int,
    tree_key: str,
    deciding_pass: str | None,
) -> tuple[bool, list[str]]:
    """Judge the entries this branch adds against the cap and the head tree.

    Returns:
        Whether the head tree's first pass stands as the owner-approved verdict, and findings.
    """
    if not added:
        return False, []
    if first_passes < cap:
        return False, [
            f"{OWNER_DECISION_FILE} adds a decision, but fewer than {cap} skill trees have "
            "a first whole-corpus pass: there is no cap to decide"
        ]
    if first_passes > cap:
        return False, [
            f"{OWNER_DECISION_FILE} cannot clear the cap: {first_passes} skill trees have a "
            f"first whole-corpus pass, and a decision covers exactly {cap}"
        ]
    matching = [e for e in added if e["tree_key"] == tree_key]
    problems = [
        f"{OWNER_DECISION_FILE} decision {e['decision_id']} names tree {e['tree_key']}, "
        f"not the head tree {tree_key}"
        for e in added
        if e["tree_key"] != tree_key
    ]
    if len(matching) > 1:
        problems.append(f"{OWNER_DECISION_FILE} holds {len(matching)} decisions for the head tree")
    elif matching and matching[0]["pass"] != deciding_pass:
        problems.append(
            f"{OWNER_DECISION_FILE} decision {matching[0]['decision_id']} approves pass "
            f"{matching[0]['pass']!r}, but the head tree's first whole-corpus pass is "
            f"{deciding_pass!r}"
        )
    return bool(matching) and not problems, problems
