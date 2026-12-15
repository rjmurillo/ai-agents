"""The act dry-run plan for ``plugin-cli-smoke.yml`` and workflow files like it.

The dry run plans one filter per job that no kept job needs, so a job that
another job needs is not planned twice. These tests pin that rule on small
workflows, on a needs cycle, and on the real smoke workflow.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.validation import run_workflow_local_test as w
from tests.lib.act_smoke_payload import REPO_ROOT, _workflow

if TYPE_CHECKING:
    from pathlib import Path

# Private to the module under test: vars() reads it with no private-member access.
act_job_filters = vars(w)["_act_job_filters"]


_NEEDS_CHAIN = """\
on: push
jobs:
  build:
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
  report:
    runs-on: ubuntu-latest
    needs: build
    steps: [{run: "true"}]
  lint:
    runs-on: ubuntu-latest
    steps: [{run: "true"}]
"""
_NEEDS_CYCLE = """\
on: push
jobs:
  first:
    runs-on: ubuntu-latest
    needs: second
    steps: [{run: "true"}]
  second:
    runs-on: ubuntu-latest
    needs: first
    steps: [{run: "true"}]
"""


def _filters(tmp_path: Path, text: str, *, full_stage: bool) -> list[list[str]]:
    wf = "wf.yml"
    (tmp_path / wf).write_text(text, encoding="utf-8")
    return act_job_filters(tmp_path, wf, [], full_stage=full_stage)


def test_the_dry_run_skips_a_job_that_a_kept_job_needs(tmp_path: Path) -> None:
    """act plans ``build`` again for ``report``, so a filter for ``build`` repeats work."""
    dry = _filters(tmp_path, _NEEDS_CHAIN, full_stage=False)
    full = _filters(tmp_path, _NEEDS_CHAIN, full_stage=True)

    if dry != [["-j", "report"], ["-j", "lint"]]:
        pytest.fail(f"dry-run filters: {dry}")
    if full != [["-j", "build"], ["-j", "report"], ["-j", "lint"]]:
        pytest.fail(f"the full stage must keep every filter: {full}")


def test_the_dry_run_keeps_every_job_of_a_needs_cycle(tmp_path: Path) -> None:
    """Every job of a cycle is needed, and an empty plan would validate nothing."""
    dry = _filters(tmp_path, _NEEDS_CYCLE, full_stage=False)

    if dry != [["-j", "first"], ["-j", "second"]]:
        pytest.fail(f"dry-run filters: {dry}")


def test_the_dry_run_of_the_smoke_workflow_is_one_plan_through_the_reporter() -> None:
    """smoke-result needs every other job, so one filter reaches each job act can plan.

    A leg is gated on outputs the dry run does not produce, so act plans no leg
    body under any filter. A CI run is the first proof of a leg's steps.
    """
    workflow = _workflow()
    others = set(workflow["jobs"]) - {"smoke-result"}
    unreached = others - set(workflow["jobs"]["smoke-result"]["needs"])
    if unreached:
        pytest.fail(f"smoke-result does not need {sorted(unreached)}, so they need a filter")

    dry = act_job_filters(REPO_ROOT, ".github/workflows/plugin-cli-smoke.yml", [])

    if dry != [["-j", "smoke-result"]]:
        pytest.fail(f"dry-run filters: {dry}")
