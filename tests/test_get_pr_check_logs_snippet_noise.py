"""get_pr_check_logs.py: snippets carry no gh prefix and no env dump (issue #7853)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(".claude/skills/github/scripts/pr/get_pr_check_logs.py")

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
        [result] = _mod.get_check_logs("o", "r", [_CHECK], max_lines, context_lines)
    return result


@pytest.mark.parametrize("source", ["job-failed", "run-failed", "run-full"])
def test_gh_prefix_is_named_once_on_the_snippet(source: str) -> None:
    [snippet] = _logs(_prefixed(_STEP), source)["Snippets"]
    assert (snippet["Job"], snippet["Step"]) == ("Validate PR", "Enforce")
    assert "\t" not in snippet["Context"]
    assert snippet["MatchedLine"] == f"{_T}##[error]PR validation failed: FAIL"


def test_job_log_names_no_step_and_keeps_its_tabs() -> None:
    [snippet] = _logs([f"{_T}ERROR:\tcolumn\tvalue"], "job")["Snippets"]
    assert snippet["Context"] == f"{_T}ERROR:\tcolumn\tvalue"
    assert "Job" not in snippet
    assert "Step" not in snippet


def test_tabs_after_the_prefix_are_log_text() -> None:
    [snippet] = _logs(_prefixed([f"{_T}ERROR:\tcolumn\tvalue"]), "run-failed")["Snippets"]
    assert snippet["Context"] == f"{_T}ERROR:\tcolumn\tvalue"


def test_text_after_a_form_feed_keeps_its_tabs_and_step() -> None:
    [snippet] = _logs(_prefixed([f"{_T}page\x0cERROR:\ta\tb"]), "run-failed")["Snippets"]
    assert snippet["Context"] == f"{_T}page\nERROR:\ta\tb"
    assert (snippet["Job"], snippet["LineNumber"]) == ("Validate PR", 2)


def test_line_without_a_prefix_is_kept_whole() -> None:
    [snippet] = _logs(["ERROR: no prefix here"], "run-failed")["Snippets"]
    assert snippet["Context"] == "ERROR: no prefix here"
    assert "Step" not in snippet


def test_snippet_does_not_cross_into_another_job() -> None:
    lines = _prefixed([f"{_T}ERROR: one"], "build", "Compile")
    lines += _prefixed([f"{_T}ERROR: two"], "lint", "Ruff")
    snippets = _logs(lines, "run-failed")["Snippets"]
    assert [(s["Job"], s["Step"], s["Context"]) for s in snippets] == [
        ("build", "Compile", f"{_T}ERROR: one"),
        ("lint", "Ruff", f"{_T}ERROR: two"),
    ]


@pytest.mark.parametrize("source", ["job", "run-failed"])
def test_env_dump_is_left_out_and_line_numbers_match_the_log(source: str) -> None:
    result = _logs(_STEP if source == "job" else _prefixed(_STEP), source)
    [snippet] = result["Snippets"]
    assert snippet["Context"].split("\n") == _STEP[:3] + _STEP[6:]
    assert (snippet["StartLine"], snippet["LineNumber"], snippet["EndLine"]) == (1, 8, 9)
    assert result["TotalLogLines"] == 9


def test_multi_line_env_value_is_part_of_the_dump() -> None:
    lines = [*_STEP[:5], "second line of the value", *_STEP[5:]]
    [snippet] = _logs(lines, "job")["Snippets"]
    assert snippet["Context"].split("\n") == _STEP[:3] + _STEP[6:]


def test_failure_word_in_the_env_dump_is_no_match() -> None:
    assert _logs(_STEP[:7], "job")["Snippets"] == []


def test_env_dump_does_not_use_the_line_budget() -> None:
    snippets = _logs(_STEP, "job", max_lines=4, context_lines=3)["Snippets"]
    kept = "\n".join(s["Context"] for s in snippets).split("\n")
    assert kept == [_STEP[2], *_STEP[6:]]


@pytest.mark.parametrize(
    "lines",
    [
        pytest.param(
            [f"{_T}##[group]Run tests", f"{_T}env:", f"{_T}  A: 1", f"{_T}ERROR: x", _STEP[6]],
            id="tool output in its own Run group",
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
    assert snippet["Context"].split("\n") == lines


def test_human_text_names_the_step_once_per_snippet() -> None:
    result = _logs(_prefixed(_STEP), "run-failed")
    text = _mod._log_text([result])
    assert text.count("Validate PR / Enforce") == 1
    assert "--- Validate PR / Enforce ---\n" in text
    assert " / " not in _mod._log_text([_logs([f"{_T}ERROR: x"], "job")])
