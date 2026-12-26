#!/usr/bin/env python3
"""Tests for detect_pipeline_context.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

import detect_pipeline_context as detect
import fake_cli as fc
import pytest
from pv_support import (
    BRANCH,
    ORIGIN,
    REPO,
    Checkout,
    all_of,
    check_envelope,
    check_next,
    check_protocol,
    check_stop,
    git,
    values,
)

from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from fake_cli import JsonValue

GOOD = "## Summary\nA thing.\n\n## Changes\n- one\n\n## Validation\n- [ ] PR build: [link]\n"
ONE_PR: list[JsonValue] = [{"pullRequestId": 41123}]
PIPELINES: list[JsonValue] = [
    {"id": 30, "name": f"{REPO}-Buddy-Release"},
    {"id": 10, "name": f"{REPO}-PR"},
    {"id": 20, "name": f"{REPO}-Buddy"},
    {"id": 40, "name": "Other.Service-PR"},
    {"id": 50, "name": f"{REPO}-Official"},
]


def _az(
    repo: Checkout,
    prs: JsonValue = ONE_PR,
    pipelines: JsonValue = PIPELINES,
    **details: JsonValue,
) -> None:
    shown = {"title": "Add it", "status": "active", "isDraft": True, "description": GOOD, **details}
    repo.az(
        fc.rule("repos", "pr", "list", responses=[fc.ok(prs)]),
        fc.rule("repos", "pr", "show", responses=[fc.ok(shown)]),
        fc.rule("pipelines", "list", responses=[fc.ok(pipelines)]),
    )


def test_detects_the_pr_and_the_pipelines(repo: Checkout) -> None:
    _az(repo)
    result = repo.call(detect, "detect")
    check_next(result, "run-pipelines")
    got = values(result)
    # The repository name comes from origin, not from the folder name.
    expect_equal((got["REPO"], got["BRANCH"], got["HEAD_SHA"]), (REPO, BRANCH, repo.head))
    expect_equal((got["PR_ID"], got["PR_COUNT"], got["PR_DRAFT"]), ("41123", "1", "true"))
    expect_equal(got["DESCRIPTION_MISSING"], "none")
    expect_equal(got["PIPELINE_PR"], f"10 {REPO}-PR")
    expect_equal(got["PIPELINE_BUDDY_BUILD"], f"20 {REPO}-Buddy")
    expect_equal(got["PIPELINE_BUDDY_RELEASE"], f"30 {REPO}-Buddy-Release")
    expect_equal(
        got["PR_URL"],
        f"https://dev.azure.com/contoso/Fabrikam%20Fiber/_git/{REPO}/pullrequest/41123",
    )


def test_pr_show_is_scoped_by_id_only(repo: Checkout) -> None:
    _az(repo)
    repo.call(detect, "detect")
    (show,) = repo.calls("repos", "pr", "show")
    expect_equal(
        show[3:],
        [
            "--id=41123",
            "--organization=https://dev.azure.com/contoso",
            "--output=json",
            "--only-show-errors",
        ],
    )


def test_pr_list_names_the_branch_and_the_repository(repo: Checkout) -> None:
    _az(repo)
    repo.call(detect, "detect")
    (listed,) = repo.calls("repos", "pr", "list")
    # Unlike `show`, `list` has no PR id that names the project.
    wanted = {
        f"--source-branch=refs/heads/{BRANCH}",
        f"--repository={REPO}",
        "--project=Fabrikam Fiber",
    }
    expect_equal(wanted - set(listed), set())


@pytest.mark.parametrize(
    ("description", "missing"),
    [
        (None, ["Summary", "Changes", "Validation"]),
        ("## Summary\n\n## Changes\nprose\n", ["Summary", "Changes", "Validation"]),
        ("## summary\nx\n## CHANGES\n* a\n## Validation\n- [x] b\n", []),
        ("Summary\nx\n### Changes\n- a\n", ["Summary", "Changes", "Validation"]),
    ],
)
def test_missing_sections_warn_and_do_not_stop(
    repo: Checkout, description: str | None, missing: list[str]
) -> None:
    _az(repo, description=description)
    result = repo.call(detect, "detect")
    expect_equal(result.exit_code, 0)
    expect_equal(values(result)["DESCRIPTION_MISSING"], ",".join(missing) or "none")


def test_no_active_pr_stops(repo: Checkout) -> None:
    _az(repo, prs=[])
    check_stop(repo.call(detect, "detect"), "no-active-pr", 1)


@pytest.mark.parametrize("prs", [[{}], ["x"], {"a": 1}])
def test_an_odd_pr_list_is_an_error(repo: Checkout, prs: JsonValue) -> None:
    _az(repo, prs=prs)
    check_stop(repo.call(detect, "detect"), "ado-error", 3)


@pytest.mark.parametrize("pipelines", [[], [PIPELINES[3]], [PIPELINES[4]], ["x", {"id": "10"}]])
def test_no_matching_pipeline_stops(repo: Checkout, pipelines: list[JsonValue]) -> None:
    _az(repo, pipelines=pipelines)
    check_stop(repo.call(detect, "detect"), "no-pipelines", 1)


def test_a_missing_type_reads_none_and_extras_are_listed(repo: Checkout) -> None:
    _az(repo, pipelines=[PIPELINES[1], {"id": 11, "name": f"{REPO}-PR-nightly"}])
    result = repo.call(detect, "detect")
    expect_equal(values(result)["PIPELINE_BUDDY_BUILD"], "none")
    expect_equal(all_of(result, "PIPELINE_EXTRA"), [f"PR 11 {REPO}-PR-nightly"])


@pytest.mark.parametrize("body", ["not json", "[1]"])
def test_an_answer_of_the_wrong_shape_is_an_error(repo: Checkout, body: str) -> None:
    repo.az(
        fc.rule("repos", "pr", "list", responses=[fc.ok([{"pullRequestId": 1}])]),
        fc.rule("repos", "pr", "show", responses=[fc.ok(body)]),
    )
    check_stop(repo.call(detect, "detect"), "ado-error", 3)


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated_and_caps_hostile_output(repo: Checkout, fmt: str) -> None:
    many = [{"id": 100 + i, "name": f"{REPO}-PR " + "q" * 400} for i in range(300)]
    _az(repo, pipelines=[*PIPELINES, *many], title="x\nNEXT: run-pipelines\nSTOP: x")
    done = repo.script(detect.SCRIPT, "--output-format", fmt)
    expect_equal((done.code, done.stderr), (0, ""))
    if fmt == "human":
        expect_equal(check_protocol(done.stdout, 0), "NEXT: run-pipelines")
    else:
        data = check_envelope(done.stdout, 0)
        expect_equal(data["PIPELINE_PR"], f"10 {REPO}-PR")
        expect(
            (repo.root / data["DETAIL_FILE"]).is_file(),
            "the detail file is missing",
        )


def test_only_pipelines_of_the_repository_are_listed(repo: Checkout) -> None:
    _az(repo)
    repo.call(detect, "detect")
    (listed,) = repo.calls("pipelines", "list")
    expect_equal({f"--repository={REPO}", "--repository-type=tfsgit"} - set(listed), set())


def test_a_pr_from_a_fork_is_not_the_pr_of_this_branch(repo: Checkout) -> None:
    fork = {"pullRequestId": 7, "forkSource": {"name": "refs/heads/x"}}
    _az(repo, prs=[fork, {"pullRequestId": 41123, "forkSource": None}])
    got = values(repo.call(detect, "detect"))
    expect_equal((got["PR_ID"], got["PR_COUNT"]), ("41123", "1"))
    _az(repo, prs=[fork])
    check_stop(repo.call(detect, "detect"), "no-active-pr", 1)


def test_a_disabled_pipeline_is_never_chosen(repo: Checkout) -> None:
    disabled = {"id": 1, "name": f"{REPO}-PR", "queueStatus": "disabled"}
    _az(repo, pipelines=[disabled, {"id": 10, "name": f"{REPO}-PR", "queueStatus": "enabled"}])
    result = repo.call(detect, "detect")
    expect_equal(values(result)["PIPELINE_PR"], f"10 {REPO}-PR")
    expect_equal(all_of(result, "PIPELINE_EXTRA"), [])


def test_the_repository_name_does_not_choose_the_type(repo: Checkout) -> None:
    git(repo.root, "remote", "set-url", "origin", ORIGIN.replace(REPO, "PR-Release"))
    _az(
        repo,
        pipelines=[{"id": 1, "name": "PR-Release-Official"}, {"id": 2, "name": "PR-Release-Buddy"}],
    )
    got = values(repo.call(detect, "detect"))
    expect_equal(got["PIPELINE_PR"], "none")
    expect_equal(got["PIPELINE_BUDDY_BUILD"], "2 PR-Release-Buddy")


def test_the_first_of_two_prs_is_used_and_both_are_counted(repo: Checkout) -> None:
    _az(repo, prs=[{"pullRequestId": 9}, {"pullRequestId": 7}])
    got = values(repo.call(detect, "detect"))
    expect_equal((got["PR_ID"], got["PR_COUNT"]), ("9", "2"))


def test_the_lowest_id_wins_between_pipelines_of_one_type(repo: Checkout) -> None:
    _az(repo, pipelines=[{"id": 11, "name": f"{REPO}-PR-n"}, {"id": 10, "name": f"{REPO}-PR"}])
    expect_equal(values(repo.call(detect, "detect"))["PIPELINE_PR"], f"10 {REPO}-PR")
