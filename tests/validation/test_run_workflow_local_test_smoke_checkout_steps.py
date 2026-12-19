"""The checkout steps that the act payload allowance may excuse.

The allowance trusts log text, so each step it names must be a checkout of this
repository. A checkout of another repository must never be excused.
"""

from __future__ import annotations

import re

import pytest

from scripts.validation import run_workflow_local_test as w
from tests.lib.act_smoke_payload import (
    _GATE_JOB,
    _SCRIPTS_STEP,
    _checkout_failure,
    _hint,
    _workflow,
)

# Private to the module under test: vars() reads it with no private-member access.
ALLOWED_CHECKOUT_STEPS = vars(w)["_ACT_SMOKE_CHECKOUT_STEPS"]


def _checkout_steps() -> list[dict]:
    return [
        step
        for job in _workflow()["jobs"].values()
        for step in job["steps"]
        if str(step.get("uses", "")).startswith("actions/checkout@")
    ]


def test_no_allowed_checkout_names_another_repository() -> None:
    """git prints the same unknown-SHA line for a foreign repository, so no excused step sets it."""
    allowed = [s for s in _checkout_steps() if s.get("name") in ALLOWED_CHECKOUT_STEPS]

    if not allowed:
        pytest.fail("no checkout step is on the allowed list")
    named = [step.get("name") for step in allowed if "repository" in (step.get("with") or {})]
    if named:
        pytest.fail(f"allowed checkout steps name another repository: {named}")


def test_a_checkout_of_another_repository_is_not_an_allowed_step() -> None:
    """The Hermes checkout names another repository, so the allowance must never cover it."""
    foreign = [s for s in _checkout_steps() if "repository" in (s.get("with") or {})]

    repositories = [s["with"]["repository"] for s in foreign]
    if repositories != ["NousResearch/hermes-agent"]:
        pytest.fail(f"unexpected foreign checkouts: {repositories}")
    allowed = [step["name"] for step in foreign if step["name"] in ALLOWED_CHECKOUT_STEPS]
    if allowed:
        pytest.fail(f"the allowance covers a foreign checkout: {allowed}")
    unpinned = [
        s["with"]["ref"] for s in foreign if not re.fullmatch(r"[0-9a-f]{40}", s["with"]["ref"])
    ]
    if unpinned:
        pytest.fail(f"a foreign checkout is not pinned to a commit: {unpinned}")


def test_a_failed_checkout_of_another_repository_still_blocks() -> None:
    """The unknown-SHA fatal line cannot excuse a step outside the allowed list."""
    foreign = next(s["name"] for s in _checkout_steps() if "repository" in (s.get("with") or {}))

    if _hint(_checkout_failure(_GATE_JOB, _SCRIPTS_STEP)) is None:
        pytest.fail("an allowed checkout failure no longer gets the hint")
    if _hint(_checkout_failure(_GATE_JOB, foreign)) is not None:
        pytest.fail(f"a failed {foreign} checkout is excused")
