"""Pin the blocked:human standard on every surface that states or applies it.

Violation V004: issue 7840 carried `blocked:human` for a check disposition, and
the dispatcher skipped it silently. These tests keep the law in root AGENTS.md
and keep the dispatcher from skipping a labeled issue without a valid statement
or a report to June.

This module pins prose only. It does not replay a dispatch cycle, so it is not
the enforcement that closes V004; the ledger entry keeps `enforcement` empty.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TypedDict, cast

import pytest
import yaml

from tests.lib.expectations import expect, expect_equal

ROOT = Path(__file__).resolve().parents[2]
VIOLATION_ID = "V004"
ANCHOR = "protocol.md#the-blockedhuman-label"
HEADING = "## The blocked:human label"
LEDGER = ".project-toolkit/factory/violations.yaml"
LABEL_WRITE = "set_issue_labels.py --owner rjmurillo --repo ai-agents --issue <n>"
LABEL_WRITES = 2  # the removal and the restore

AGENTS_PHRASES = (
    "`blocked:human` only for a Richard-only step",
    "(his credential/payment/physical act) or irreversible decision",
    "never a check disposition, design/review call, agent/June judgment",
    "applier names the step on the issue, same action; unnamed->remove on sight",
    "June tells Richard promptly, never silent",
)

PROTOCOL_PHRASES = (
    HEADING,
    (
        "a step only Richard can perform (a credential only he holds, a payment, a physical"
        " action) or an irreversible decision. Almost nothing qualifies."
    ),
    "A disposition for a report-only or other non-required check is an agent decision.",
    "A label without that comment is invalid.",
    "or the irreversible decision, and gives the hard block proof above.",
    "Post the comment that links this section before removing the label, and reread once more",
    "removes it on sight",
    "A valid label never sits silently.",
    "check dispositions,",
)

DISPOSITION_SURFACES = {
    "src/claude/skills/github/references/required-vs-optional-checks.md": (
        "The disposition is the agent's decision. It needs no owner approval"
    ),
    "docs/autonomous-pr-monitor.md": (
        "The disposition is an agent decision, not an owner approval."
    ),
}

DISPATCH_SURFACES = (
    ".project-toolkit/factory/dispatcher/dispatcher.md",
    ".project-toolkit/factory/dispatcher/README.md",
)

_UNCONDITIONAL_SKIP = re.compile(
    r"skip[^.]*?(?:issues labeled `?blocked:human`?|`?blocked:human`? (?:label|issues))"
    r"(?=[,.;)]|\s*$)",
    re.IGNORECASE,
)


def _read(relative: str) -> str:
    """Read a tracked file with its whitespace collapsed, so a rewrap keeps a phrase.

    Returns:
        The file text with every run of whitespace replaced by one space.
    """
    return " ".join((ROOT / relative).read_text(encoding="utf-8").split())


def skips_blocked_human_unconditionally(text: str) -> bool:
    """Say whether a skip list drops every blocked:human issue with no condition.

    Returns:
        True when the text skips a labeled issue without asking for a valid statement.
    """
    return _UNCONDITIONAL_SKIP.search(text) is not None


class _Entry(TypedDict):
    id: str
    rule: str
    enforcement: list[str]


def _ledger_entry(identifier: str) -> _Entry:
    raw = (ROOT / LEDGER).read_text(encoding="utf-8")
    ledger = cast("dict[str, list[_Entry]]", yaml.safe_load(raw))
    entries = {row["id"]: row for row in ledger["violations"]}
    expect(identifier in entries, f"{identifier} is missing from the violation ledger")
    return entries[identifier]


def test_ledger_records_the_violation_and_points_to_the_rule() -> None:
    entry = _ledger_entry(VIOLATION_ID)
    expect(entry["rule"].endswith(ANCHOR), "V004 points to another rule")
    expect_equal(entry["enforcement"], [])


@pytest.mark.parametrize("phrase", AGENTS_PHRASES)
def test_root_agents_states_the_standard(phrase: str) -> None:
    expect(phrase in _read("AGENTS.md"), f"root AGENTS.md lost: {phrase}")


@pytest.mark.parametrize("phrase", PROTOCOL_PHRASES)
def test_protocol_states_the_standard(phrase: str) -> None:
    text = _read(".project-toolkit/factory/protocol.md")
    expect(phrase in text, f"protocol.md lost: {phrase!r}")


def test_protocol_heading_is_unique_so_the_anchor_resolves() -> None:
    text = _read(".project-toolkit/factory/protocol.md")
    expect_equal(text.count(HEADING), 1)


@pytest.mark.parametrize("relative", DISPATCH_SURFACES)
def test_dispatcher_links_the_rule_and_never_skips_unconditionally(relative: str) -> None:
    text = _read(relative)
    expect(ANCHOR in text, f"{relative} does not link the blocked:human rule")
    expect(
        not skips_blocked_human_unconditionally(text),
        f"{relative} skips every blocked:human issue with no condition",
    )


def test_dispatcher_reports_valid_labels_to_june() -> None:
    text = _read(".project-toolkit/factory/dispatcher/dispatcher.md")
    expect("Report a valid one to June" in text, "no report to June")
    expect("in every milestone each cycle" in text, "a later milestone hides a label")
    expect("carries that issue's line" in text, "a confirmed report is sent again")
    expect("is newer than `last_reported_at`" in text, "an old report blocks every daily repeat")
    expect("`last_reported_at` is 24 hours old" in text, "no daily limit on repeats")
    expect("restore the label and skip the issue" in text, "a late statement is lost")
    expect("Never skip one silently." in text, "the silent skip is not ruled out")
    expect("unless step 6 owes June a blocked:human report" in text, "step 7 ends silently")
    expect("reread the issue in the same cycle" in text, "removal ignores a new statement")
    expect("apply the other skip conditions above" in text, "removal skips the other guards")
    expect(
        text.count(LABEL_WRITE) == LABEL_WRITES,
        "a label write does not name the factory repository",
    )


def test_runner_reporting_rule_and_state_carry_the_report() -> None:
    text = _read(".project-toolkit/factory/dispatcher/README.md")
    expect("A queue issue carries a valid `blocked:human` label" in text, "no reporting event")
    expect(
        "the outbox above" not in text.split("## Reporting rule")[1], "reports use the quota outbox"
    )
    shape = _read(".project-toolkit/factory/dispatcher/state-record.md")
    expect('"blocked_human_reports": []' in shape, "the record shape has no report field")
    expect(
        "with that issue's line, newer than any `last_reported_at`." in text,
        "the runner resends a confirmed report",
    )


@pytest.mark.parametrize(("relative", "phrase"), sorted(DISPOSITION_SURFACES.items()))
def test_disposition_is_an_agent_decision(relative: str, phrase: str) -> None:
    expect(phrase in _read(relative), f"{relative} does not say who decides a disposition")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Skip issues labeled friction, issues labeled blocked:human, issues with", True),
        ("| Skips | `friction` label, `blocked:human` label, an open", True),
        ("Skip blocked:human issues.", True),
        ("Skip issues labeled `blocked:human`.", True),
        ("issues labeled blocked:human that carry a valid statement", False),
        ("Skip a `blocked:human` label with a valid statement", False),
        ("A queue issue carries a valid `blocked:human` label.", False),
    ],
)
def test_unconditional_skip_detector(text: str, *, expected: bool) -> None:
    expect_equal(skips_blocked_human_unconditionally(text), expected)
