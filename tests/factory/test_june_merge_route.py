"""Pin the Beads route that takes a merge ruling to June.

The protocol told threads to keep merge approvals away from Richard and to use
June, but not how to reach June. These tests keep the route in the section that
states the rule, and keep the other factory files linked to that section.

This module pins prose only. It does not replay a merge decision.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.lib.expectations import expect, expect_equal

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ".project-toolkit/factory/protocol.md"
HEADING = "## Lights-out escalation"
ANCHOR = "protocol.md#lights-out-escalation"

ROUTE_PHRASES = (
    "June is the agent Muse, and the Beads assignee is `muse`.",
    "Pass your agent name as `actor` on every Beads write below",
    "Call `beads_create` with `issue_type: task` and the title",
    "the PR URL, the full head SHA, the check state",
    "`June ruling: MERGE <head SHA>` or `June ruling: HOLD <head SHA>`",
    "`beads_create` takes no assignee",
    '`expected_assignee: ""` and `assignee: muse`',
    "Read the item back with `beads_show` and check that the assignee is `muse`.",
    "`include_comments: true`",
    "do not report the request as seen until June answers.",
    "Only a comment in the form from step 1 is a ruling, and it covers only the head SHA it names.",
    "Never post a ruling comment yourself, through any client,",
    "cite the comment ID when you act on a ruling.",
    "If HOLD and MERGE both name the head SHA, HOLD wins.",
    "report the request as pending and put the item ID in your handoff",
    "After a new push, close the item as in step 5 and send a new request.",
    (
        "Only the assignee can close it, so first call `beads_reassign` with "
        "`expected_assignee: muse` and your agent name as `assignee`."
    ),
    "call `beads_close` with the outcome in a `reason` of at most 255 characters.",
    "report the ruling as not routed, with the error and any item ID.",
    "Do not ask Richard instead.",
)

LINKING_SURFACES = (
    ".project-toolkit/factory/director.md",
    ".project-toolkit/factory/threads.md",
    ".project-toolkit/factory/dispatcher/dispatcher.md",
    ".project-toolkit/factory/dispatcher/README.md",
)


def _escalation_section() -> str:
    # Collapse whitespace so a rewrap of the prose keeps a phrase whole.
    text = (ROOT / PROTOCOL).read_text(encoding="utf-8")
    expect_equal(text.count(f"{HEADING}\n"), 1)
    section = text.split(f"{HEADING}\n")[1].split("\n## ")[0]
    return " ".join(section.split())


@pytest.mark.parametrize("phrase", ROUTE_PHRASES)
def test_escalation_section_states_the_route(phrase: str) -> None:
    expect(phrase in _escalation_section(), f"the escalation section lost: {phrase!r}")


def test_route_comes_after_the_merge_approval_rule() -> None:
    section = _escalation_section()
    rule = section.index("Keep merge-approval requests away from Richard.")
    expect(rule < section.index("`beads_create`"), "the route precedes the rule it serves")


@pytest.mark.parametrize("relative", LINKING_SURFACES)
def test_factory_files_link_the_section(relative: str) -> None:
    text = (ROOT / relative).read_text(encoding="utf-8")
    expect(ANCHOR in text, f"{relative} does not link the escalation section")
