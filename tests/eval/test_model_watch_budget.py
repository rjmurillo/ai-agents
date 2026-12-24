"""Tests for the model_watch.py time budget: job timeout, planning sum, reserve, and prose."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import pytest

from tests.eval.model_watch_helpers import (
    REPO,
    catalog,
    mwc,
    mwck,
    mwr,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

WORKFLOW = REPO / ".github" / "workflows" / "model-release-benchmarks.yml"
README = REPO / "evals" / "model-watch" / "README.md"
SHIPPED = mwr.load_registry(REPO / mwr.DEFAULT_REGISTRY).corpora
THREE_NEW = catalog(**{"claude-opus-5-6": "2026-12-21", "claude-sonnet-5-6": "2026-12-22"})
THREE_NEW["anthropic"]["models"]["claude-haiku-5-6"] = {"name": "undated"}


def budget_s() -> int:
    fetches = sum(1 for corpus in SHIPPED if corpus.prepare_fetch)
    live_and_dry = len(SHIPPED) * (mwc.LIVE_TIMEOUT_S + mwc.DRY_RUN_TIMEOUT_S)
    return live_and_dry + fetches * mwc.FETCH_TIMEOUT_S


def test_live_budget_fits_the_job_timeout() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, re.MULTILINE)
    if found is None:
        pytest.fail("no timeout-minutes in the workflow")
    job_s = int(found.group(1)) * 60
    expect(budget_s() < job_s, f"one live model needs {budget_s()}s, the job allows {job_s}s")


def test_plan_budget_fits_the_job_timeout() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, re.MULTILINE)
    if found is None:
        pytest.fail("no timeout-minutes in the workflow")
    fetches = sum(1 for corpus in SHIPPED if corpus.prepare_fetch)
    planned = mwck.MAX_PLANNED_MODELS_PER_RUN * len(SHIPPED) * mwc.DRY_RUN_TIMEOUT_S
    need = planned + fetches * mwc.FETCH_TIMEOUT_S
    expect(need < int(found.group(1)) * 60, f"a capped planning run needs {need}s")


def test_job_budget_constant_matches_the_workflow_timeout() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r"^\s*timeout-minutes:\s*(\d+)\s*$", text, re.MULTILINE)
    if found is None:
        pytest.fail("no timeout-minutes in the workflow")
    expect_equal(mwc.JOB_BUDGET_S, int(found.group(1)) * 60)
    expect_equal(mwc.JOB_RESERVE_S, 15 * 60)
    expect(
        mwc.live_budget_s(SHIPPED) + mwc.JOB_RESERVE_S < mwc.JOB_BUDGET_S,
        "one live model plus the reserve fits the job timeout",
    )


def plan_budget_s() -> int:
    fetches = sum(1 for corpus in SHIPPED if corpus.prepare_fetch)
    planned = mwck.MAX_PLANNED_MODELS_PER_RUN * len(SHIPPED) * mwc.DRY_RUN_TIMEOUT_S
    return planned + fetches * mwc.FETCH_TIMEOUT_S


@pytest.mark.parametrize("path", [README, WORKFLOW], ids=["readme", "workflow"])
def test_prose_states_the_planning_sum_and_the_reserve(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    planning = re.search(r"[Pp]lanning[\s#]+takes[\s#]+at[\s#]+most[\s#]+(\d+)[\s#]+min", text)
    reserve = re.search(r"reserve[\s#]+of[\s#]+(\d+)[\s#]+min", text)
    if planning is None or reserve is None:
        pytest.fail(f"{path.name} does not state the planning sum and the reserve")
    expect_equal(int(planning.group(1)), plan_budget_s() // 60)
    expect_equal(int(reserve.group(1)), mwc.JOB_RESERVE_S // 60)


def test_runtime_live_budget_matches_the_prose_budget() -> None:
    expect_equal(mwc.live_budget_s(SHIPPED), budget_s())


@pytest.mark.parametrize("path", [README, WORKFLOW], ids=["readme", "workflow"])
def test_budget_prose_states_the_computed_minutes(path: Path) -> None:
    found = re.search(r"costs at most (\d+) min", path.read_text(encoding="utf-8"))
    if found is None:
        pytest.fail(f"{path.name} does not state the budget")
    expect_equal(int(found.group(1)), budget_s() // 60)


def test_readme_quotes_each_deferral_reason_as_the_code_says_it() -> None:
    readme = " ".join(README.read_text(encoding="utf-8").split())
    reasons = [
        mwck.LIVE_CAP_REASON,
        mwck.PLAN_CAP_REASON,
        mwc.TIME_REASON,
        mwc.RACED_REASON,
        mwc.CREDENTIAL_REASON,
    ]
    for reason in reasons:
        expect(reason in readme, f"the README does not quote {reason!r}")
