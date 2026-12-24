"""Pin the worker retry budget on every factory surface that states or applies it.

Issue #8339: one session retried a dead lookup 17 times across its wakes (#8265). The
worker brief owns the rule. These tests fail when the count, an exit, the count across
wakes, or the rule-defect policy leaves a surface. They pin prose only.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.lib.expectations import expect

ROOT = Path(__file__).resolve().parents[2]
DISPATCHER = ".project-toolkit/factory/dispatcher/dispatcher.md"
JUDGE = ".project-toolkit/operations/friction-judge/README.md"
HYPOTHESIZE = ".project-toolkit/factory/improvement-loop/prompts/hypothesize.md"
FIX_TARGET = f"factory definition: {DISPATCHER}"

BRIEF_PHRASES = (
    "Three identical failures of one call end the loop.",
    "Make no fourth identical call.",
    (
        "Identical means the same tool, target, and error, apart from a timestamp or an ID in"
        " the error text."
    ),
    "Record each failure and its count in `.project-toolkit/scratch/retry-budget.md`",
    "read the count before the first call of a turn",
    "The count survives a new turn and other calls in between.",
    "Only a success, or a change that the error depends on, resets it",
    "a code edit before a test rerun",
    "proof from a different call that an outage cleared",
    "A poll that reports pending is not a failure.",
    "a refusal ends the call at the first failure, and no exit goes around a denial",
    "After a write with an unknown result, read its target before you send the write again.",
    "**Change surface.** Get the same result through another permitted tool, script, or source",
    (
        "**Abandon the step with evidence.** Record the call, the error, the count, and the"
        " surfaces tried on the PR or issue, without credentials or private paths. When neither"
        " takes a write, put them in your report."
    ),
    "A required check that you abandon stays unproved and blocks the merge.",
)

DISPATCHER_PHRASES = (
    "also binds each cycle's own calls",
    (
        "its count restarts with each cycle, because a cycle must see that an outage cleared."
        " After the third identical failure in a cycle, record the call, the step, the count, and"
        " the routes tried as a [failure in state](README.md#state-contract)."
    ),
    "Then use another permitted route, or continue the cycle without the step.",
    "A call that state lists as spent gets one probe in each later cycle, not three.",
    "A failed probe keeps the entry, and a success removes it.",
    "June owns the fix: a reviewed PR",
    "Step 7 wins when T3 or `gh` is unreachable, and so does every rule",
    "the first probe of a new cycle",
    "a replay of a saved request ID after a lost response",
    "a nudge retry that the [README](README.md#state) permits",
    "the quota outage canary",
    "is a rule defect, not a worker defect",
    f"`{FIX_TARGET}`",
    "A broken tool that the run also retried keeps its own target in its own filing.",
)

FILING_PHRASES = {
    JUDGE: ("a rule defect, not a worker defect", f"| `factory definition` | `{DISPATCHER}` |"),
    HYPOTHESIZE: (
        "is a rule defect, not a worker defect",
        "Name it to June in the T3 thread",
        "When the issue's fix target is that rule, take the exit below.",
        "Otherwise fix the call that failed at its own target.",
    ),
}


def _section(relative: str, heading: str) -> str:
    """Read one level-2 section with its whitespace collapsed, so a rewrap keeps a phrase.

    Returns:
        The section body on one line.
    """
    text = (ROOT / relative).read_text(encoding="utf-8")
    found = re.search(
        rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL
    )
    expect(found is not None, f"{relative} has no section {heading!r}")
    return " ".join(found.group(1).split()) if found else ""


@pytest.mark.parametrize("phrase", BRIEF_PHRASES)
def test_the_worker_brief_states_the_budget(phrase: str) -> None:
    """The count, what counts as the same call, and both exits reach every worker."""
    expect(phrase in _section(DISPATCHER, "Worker brief"), f"the worker brief lost {phrase!r}")


@pytest.mark.parametrize("phrase", DISPATCHER_PHRASES)
def test_the_dispatcher_applies_the_budget(phrase: str) -> None:
    """The dispatcher is bound too, keeps its replays, and names the rule-defect policy."""
    expect(phrase in _section(DISPATCHER, "Retry budget"), f"the dispatcher lost {phrase!r}")


def test_state_keeps_a_spent_budget() -> None:
    """The next cycle reads the entry, so the cap on failures may not drop it."""
    contract = " ".join((ROOT / DISPATCHER).with_name("README.md").read_text("utf-8").split())
    for phrase in (
        "A spent [retry budget](dispatcher.md#retry-budget) adds the call, the step, the count,",
        "keeps the 20 newest entries, and each spent retry budget until its call succeeds.",
    ):
        expect(phrase in contract, f"the state contract lost {phrase!r}")


def test_every_cycle_reaches_the_budget() -> None:
    """The cycle steps link the section, so a runner that follows them reads it."""
    text = (ROOT / DISPATCHER).read_text(encoding="utf-8")
    steps = re.search(r"^Each cycle:\n(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    expect(
        steps is not None and "[retry budget](#retry-budget)" in steps.group(1),
        "no cycle step applies the retry budget",
    )


@pytest.mark.parametrize("surface", [JUDGE, HYPOTHESIZE])
def test_a_filing_past_the_budget_is_a_rule_defect(surface: str) -> None:
    """The filer and the improvement loop both blame the rule, not the worker."""
    path = ROOT / surface
    text = " ".join(path.read_text(encoding="utf-8").split())
    link = re.search(r"\]\(([^)#]+)#retry-budget\)", text)
    expect(link is not None, f"{surface} does not link the retry budget")
    if link:
        target = (path.parent / link.group(1)).resolve()
        expect(target == ROOT / DISPATCHER, f"{surface} links {target}")
    for phrase in FILING_PHRASES[surface]:
        expect(phrase in text, f"{surface} lost {phrase!r}")
