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
    "The same failing call three times in a row ends the loop.",
    "Make no fourth identical call.",
    "the same tool, target, and error",
    "Count across turns and wakes",
    "**Change surface.**",
    "**Abandon the step with evidence.**",
    "a refusal ends the call at the first failure",
)

DISPATCHER_PHRASES = (
    "also binds each cycle's own calls",
    "a replay of a saved request ID after a lost response",
    "the one canary per cycle in quota outage mode",
    "is a rule defect, not a worker defect",
    f"`{FIX_TARGET}`",
)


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


def test_every_cycle_reaches_the_budget() -> None:
    """The cycle steps link the section, so a runner that follows them reads it."""
    steps = (ROOT / DISPATCHER).read_text(encoding="utf-8").partition("## Worker model routing")[0]
    expect("[retry budget](#retry-budget)" in steps, "no cycle step applies the retry budget")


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
    expect(
        "not a worker defect" in text or "not the worker" in text, f"{surface} blames the worker"
    )
    expect("factory definition" in text, f"{surface} names no factory fix target")
