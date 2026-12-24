"""get_pr_check_logs.py: snippets carry no gh prefix and no env dump (issue #7853)."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

# A name of its own: test_get_pr_check_logs.py patches "get_pr_check_logs.<name>"
# strings, and a second import under that name would take the patches away from it.
_mod = import_skill_script(
    ".claude/skills/github/scripts/pr/get_pr_check_logs.py", "get_pr_check_logs_snippet_noise_copy"
)

_T = "2026-11-28T02:45:10.5934274Z "
_CHECK = {"Name": "Validate PR", "DetailsUrl": "https://github.com/o/r/actions/runs/1/job/2"}

# The failed step of run 46099206779, job 140837585689 (PR #7654), values shortened.
_STEP = [
    f"\ufeff{_T}##[group]Run python3 enforce.py",
    f"{_T}python3 enforce.py",
    f"{_T}shell: /usr/bin/bash -e {{0}}",
    f"{_T}env:",
    f"{_T}  GH_TOKEN: ***",
    f"{_T}  OVERALL_STATUS: FAIL",
    f"{_T}##[endgroup]",
    f"{_T}##[error]PR validation failed: FAIL",
    f"{_T}##[error]Process completed with exit code 1.",
]

_MARKER = f"{_T}env: [2 lines left out]"
_KEPT = [*_STEP[:3], _MARKER, *_STEP[6:]]


def _prefixed(lines: list[str], job: str = "Validate PR", step: str = "Enforce") -> list[str]:
    return [f"{job}\t{step}\t{line}" for line in lines]


def _logs(lines: list[str], source: str, max_lines: int = 160, context_lines: int = 30):
    log = {
        "Success": True,
        "Content": "\n".join(lines) + "\n",
        "Source": source,
        "Scope": "run" if source.startswith("run") else "job",
    }
    with (
        patch.object(_mod, "get_failed_steps", return_value={"Steps": []}),
        patch.object(_mod, "fetch_workflow_run_logs", return_value=log),
    ):
        [result] = _mod.get_check_logs(
            "o", "r", [_CHECK], _mod.LogExcerpt(max_lines, context_lines)
        )
    return result


@pytest.mark.parametrize("source", ["job-failed", "run-failed", "run-full"])
def test_gh_prefix_is_named_once_on_the_snippet(source: str) -> None:
    [snippet] = _logs(_prefixed(_STEP), source)["Snippets"]
    expect_equal((snippet["Job"], snippet["Step"]), ("Validate PR", "Enforce"))
    expect("\t" not in snippet["Context"], "a context line still has the prefix")
    expect_equal(snippet["MatchedLine"], f"{_T}##[error]PR validation failed: FAIL")


def test_job_log_names_no_step_and_keeps_its_tabs() -> None:
    [snippet] = _logs([f"{_T}ERROR:\tcolumn\tvalue"], "job")["Snippets"]
    expect_equal(snippet["Context"], f"{_T}ERROR:\tcolumn\tvalue")
    expect("Job" not in snippet, "Job is set")
    expect("Step" not in snippet, "Step is set")


def test_tabs_after_the_prefix_are_log_text() -> None:
    [snippet] = _logs(_prefixed([f"{_T}ERROR:\tcolumn\tvalue"]), "run-failed")["Snippets"]
    expect_equal(snippet["Context"], f"{_T}ERROR:\tcolumn\tvalue")


def test_text_after_a_form_feed_keeps_its_tabs_and_step() -> None:
    [snippet] = _logs(_prefixed([f"{_T}page\x0cERROR:\ta\tb"]), "run-failed")["Snippets"]
    expect_equal(snippet["Context"], f"{_T}page\nERROR:\ta\tb")
    expect_equal((snippet["Job"], snippet["LineNumber"]), ("Validate PR", 2))


def test_line_without_a_prefix_is_kept_whole() -> None:
    [snippet] = _logs(["ERROR: no prefix here"], "run-failed")["Snippets"]
    expect_equal(snippet["Context"], "ERROR: no prefix here")
    expect("Step" not in snippet, "Step is set")


def test_context_stops_at_a_step_that_did_not_fail() -> None:
    lines = _prefixed([f"{_T}ERROR: one"], "build", "Compile")
    lines += _prefixed([f"{_T}all good"], "lint", "Ruff")
    [snippet] = _logs(lines, "run-failed")["Snippets"]
    expect_equal((snippet["Job"], snippet["Context"]), ("build", f"{_T}ERROR: one"))


def test_context_does_not_jump_to_a_later_step_of_the_same_name() -> None:
    lines = _prefixed([f"{_T}ERROR: one"], step="Run make")
    lines += _prefixed([f"{_T}ok"], step="Setup")
    lines += _prefixed([f"{_T}all good"], step="Run make")
    [snippet] = _logs(lines, "run-failed")["Snippets"]
    expect_equal(snippet["Context"], f"{_T}ERROR: one")


def test_snippet_does_not_cross_into_another_job() -> None:
    lines = _prefixed([f"{_T}ERROR: one"], "build", "Compile")
    lines += _prefixed([f"{_T}ERROR: two"], "lint", "Ruff")
    snippets = _logs(lines, "run-failed")["Snippets"]
    expect_equal(
        [(s["Job"], s["Step"], s["Context"]) for s in snippets],
        [
            ("build", "Compile", f"{_T}ERROR: one"),
            ("lint", "Ruff", f"{_T}ERROR: two"),
        ],
    )


@pytest.mark.parametrize("source", ["job", "run-failed"])
def test_env_dump_is_left_out_and_line_numbers_match_the_log(source: str) -> None:
    result = _logs(_STEP if source == "job" else _prefixed(_STEP), source)
    [snippet] = result["Snippets"]
    expect_equal(snippet["Context"].split("\n"), _KEPT)
    expect_equal((snippet["StartLine"], snippet["LineNumber"], snippet["EndLine"]), (1, 8, 9))
    expect_equal(result["TotalLogLines"], 9)


def test_multi_line_env_value_is_part_of_the_dump() -> None:
    lines = [*_STEP[:5], "second line of the value", *_STEP[5:]]
    [snippet] = _logs(lines, "job")["Snippets"]
    marker = f"{_T}env: [3 lines left out]"
    expect_equal(snippet["Context"].split("\n"), [*_STEP[:3], marker, *_STEP[6:]])


def test_env_text_inside_a_value_does_not_restart_the_dump() -> None:
    lines = [*_STEP[:6], f"{_T}  YAML: a: 1", "env:", "  B: 2", *_STEP[6:]]
    [snippet] = _logs(lines, "job")["Snippets"]
    marker = f"{_T}env: [5 lines left out]"
    expect_equal(snippet["Context"].split("\n"), [*_STEP[:3], marker, *_STEP[6:]])


def test_failure_word_in_the_env_dump_is_no_match() -> None:
    expect_equal(_logs(_STEP[:7], "job")["Snippets"], [])


def test_env_dump_uses_one_line_of_the_budget() -> None:
    snippets = _logs(_STEP, "job", max_lines=4, context_lines=3)["Snippets"]
    kept = "\n".join(s["Context"] for s in snippets).split("\n")
    expect_equal(kept, [_MARKER, *_STEP[6:]])


@pytest.mark.parametrize(
    "lines",
    [
        pytest.param(
            [f"{_T}##[group]Run tests", f"{_T}env:", f"{_T}  A: 1", f"{_T}ERROR: x", _STEP[6]],
            id="tool output in its own Run group",
        ),
        pytest.param(
            [f"{_T}##[group]Run smoke", f"{_T}env:", f"{_T}  FAILED test_login: x", _STEP[6]],
            id="indented tool output",
        ),
        pytest.param(
            [f"{_T}##[group]Run a", f"{_T}env:", f"{_T}  A: 1", f"{_T}shell: ERROR", _STEP[6]],
            id="env in the echoed command",
        ),
        pytest.param(
            [f"{_T}##[group]Config", f"{_T}env:", f"{_T}  ERROR: x", _STEP[6]],
            id="another group",
        ),
        pytest.param([f"{_T}env:", f"{_T}  ERROR: x", _STEP[6]], id="no group"),
        pytest.param([*_STEP[:6], f"{_T}  ERROR: x"], id="group with no end"),
        pytest.param(
            [*_STEP[:6], f"{_T}##[group]Next", f"{_T}  ERROR: x", _STEP[6]],
            id="group cut off by the next group",
        ),
    ],
)
def test_env_text_that_is_no_dump_is_kept(lines: list[str]) -> None:
    [snippet] = _logs(lines, "job")["Snippets"]
    expect_equal(snippet["Context"].split("\n"), lines)


def _human_text(capsys, lines: list[str], source: str) -> str:
    log = {"Success": True, "Content": "\n".join(lines), "Source": source, "Scope": "job"}
    checks = {"Success": True, "Number": 1, "Checks": [{**_CHECK, "Conclusion": "FAILURE"}]}
    with (
        patch.object(_mod, "assert_gh_authenticated"),
        patch.object(_mod, "resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
        patch.object(_mod, "get_failed_steps", return_value={"Steps": []}),
        patch.object(_mod, "fetch_workflow_run_logs", return_value=log),
    ):
        _mod.main(["--checks-input", json.dumps(checks), "--output-format", "human"])
    return capsys.readouterr().out


def test_human_text_names_the_step_once_per_snippet(capsys) -> None:
    text = _human_text(capsys, _prefixed(_STEP), "run-failed")
    expect_equal(text.count("--- Validate PR / Enforce ---\n"), 1)
    expect_equal(text.count("Enforce"), 1)


def test_human_text_of_a_job_log_has_no_step_heading(capsys) -> None:
    text = _human_text(capsys, [f"{_T}ERROR: x"], "job")
    expect(f"\n{_T}ERROR: x" in text, "the log line is missing")
    expect("---" not in text, "a step heading is shown")
