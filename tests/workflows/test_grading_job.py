"""The CI job that grades with the base tests, and the rules that send workers to it.

Issue #8615. The job must run on every event, take the grader from main, hold no
write permission, and block ``test-result``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, TypedDict

import pytest
import yaml

from scripts.factory import loop_grade
from scripts.grading import run, tree
from tests.lib.expectations import expect, expect_equal

ROOT = Path(__file__).resolve().parents[2]
FACTORY = ROOT / ".project-toolkit" / "factory"
WORKFLOW = ROOT / ".github" / "workflows" / "pytest.yml"
JOB = "grading-restore-guard"
STEPS = [
    "step-security/harden-runner",
    "actions/checkout",
    "./.github/actions/setup-code-env",
    "scripts.grading",
    "actions/upload-artifact",
]
RUNS = 3

Step = TypedDict(
    "Step",
    {
        "uses": str,
        "run": str,
        "if": str,
        "continue-on-error": bool,
        "with": dict[str, object],
        "env": dict[str, str],
    },
    total=False,
)
Job = TypedDict(
    "Job",
    {
        "name": str,
        "needs": list[str],
        "if": str,
        "continue-on-error": bool,
        "permissions": dict[str, str],
        "timeout-minutes": int,
        "steps": list[Step],
    },
    total=False,
)


@pytest.fixture(name="jobs")
def _jobs() -> dict[str, Job]:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def _step(job: Job, key: Literal["uses", "run"], text: str) -> Step:
    found = [step for step in job["steps"] if text in step.get(key, "")]
    expect_equal(len(found), 1)
    return found[0]


def test_the_workflow_runs_for_each_pull_request_to_main() -> None:
    # YAML reads the key `on` as true.
    events = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))[True]

    expect_equal(events["pull_request"], {"branches": ["main"]})


def test_the_job_has_no_gate_of_its_own(jobs: dict[str, Job]) -> None:
    expect_equal({"needs", "if", "continue-on-error"} & jobs[JOB].keys(), set())


def test_no_other_step_can_replace_the_grader(jobs: dict[str, Job]) -> None:
    steps = jobs[JOB]["steps"]
    expect_equal(len(steps), len(STEPS))

    for step, name in zip(steps, STEPS, strict=True):
        expect(name in step.get("uses", step.get("run", "")), f"{name} is not at its place")


def test_the_grader_comes_from_main(jobs: dict[str, Job]) -> None:
    options = _step(jobs[JOB], "uses", "actions/checkout@")["with"]

    expected = {
        "ref": "refs/heads/main",
        "fetch-depth": 0,
        "persist-credentials": False,
    }
    expect_equal(options, expected)


def test_code_under_test_finds_no_token_that_can_write(jobs: dict[str, Job]) -> None:
    expect_equal(jobs[JOB]["permissions"], {"contents": "read", "pull-requests": "read"})


def test_the_job_blocks_on_the_grade(jobs: dict[str, Job]) -> None:
    step = _step(jobs[JOB], "run", "scripts.grading")

    command = "uv run --frozen --extra dev python -m scripts.grading --ci"
    expected = f"mkdir -p artifacts && {command} --record artifacts/grade-record.json"
    expect_equal(step["run"], expected)
    expect_equal(step["env"], {"GH_TOKEN": "${{ github.token }}"})
    # Another key, such as `shell`, can hide the exit status.
    expect_equal(set(step), {"name", "env", "run"})


def test_the_record_is_kept_when_the_grade_is_red(jobs: dict[str, Job]) -> None:
    step = _step(jobs[JOB], "uses", "actions/upload-artifact@")
    # A retry after a ruling uploads again, and one name must not come twice in a run.
    expect_equal(step["with"]["name"], "grade-record-${{ github.run_attempt }}")

    expect_equal(step["if"], "always()")
    expect_equal(step["with"]["path"], "artifacts/")


def test_the_job_has_time_for_all_runs(jobs: dict[str, Job]) -> None:
    # The checkout and the setup took 28 to 44 s in 12 jobs of run 52673274024 on 2026-12-30.
    # A slow install must not stop the job before the grader writes the record.
    longest = 120 + tree.SETUP_SECONDS + RUNS * run.RUN_SECONDS

    expect(jobs[JOB]["timeout-minutes"] * 60 >= longest, "the job stops first")


def test_the_required_check_needs_the_grade(jobs: dict[str, Job]) -> None:
    result = jobs["test-result"]
    step = _step(result, "run", "require_job_results.py")

    expect(JOB in result["needs"], "test-result does not need the job")
    expect_equal(step["env"]["GRADING_RESTORE_RESULT"], f"${{{{ needs.{JOB}.result }}}}")
    expect("--check GRADING_RESTORE_RESULT success" in step["run"], step["run"])


def test_the_improvement_loop_reads_these_two_checks(jobs: dict[str, Job]) -> None:
    # The loop finds a check by its name, so a new name here would hide a red grade from it.
    expect_equal(jobs[JOB]["name"], loop_grade.GRADE_JOB)
    expect_equal(jobs["test-result"]["name"], loop_grade.SUMMARY_JOB)


def test_the_worker_brief_and_the_merge_rule_name_the_grader() -> None:
    text = (FACTORY / "dispatcher" / "dispatcher.md").read_text(encoding="utf-8")
    sections = {part.partition("\n")[0]: part for part in text.split("\n## ")}

    expect("python -m scripts.grading" in sections["Worker brief"], "worker brief")
    for name in ("Worker brief", "Merge train"):
        expect("../grading.md#before-a-merge" in sections[name], name)


def test_the_page_names_the_limits_that_the_code_has() -> None:
    text = (FACTORY / "grading.md").read_text(encoding="utf-8")

    expect(f"One run has {run.RUN_SECONDS} seconds" in text, "the time limit of a run differs")
    expect(f"One install has {tree.SETUP_SECONDS} seconds" in text, "the limit of an install")
