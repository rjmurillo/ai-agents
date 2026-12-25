"""Tests for detect_pipeline_context.py."""

from __future__ import annotations

from typing import Any

import _fake_cli as fc
import detect_pipeline_context as detect
import pytest
from _pv_support import (
    BRANCH,
    REPO,
    Checkout,
    all_of,
    assert_envelope,
    assert_protocol,
    assert_stop,
    values,
)

GOOD = "## Summary\nA thing.\n\n## Changes\n- one\n\n## Validation\n- [ ] PR build: [link]\n"
PIPELINES = [
    {"id": 30, "name": f"{REPO}-Buddy-Release"},
    {"id": 10, "name": f"{REPO}-PR"},
    {"id": 20, "name": f"{REPO}-Buddy"},
    {"id": 40, "name": "Other.Service-PR"},
    {"id": 50, "name": f"{REPO}-Official"},
]


def _az(repo: Checkout, prs: Any = None, pipelines: Any = None, **details: Any) -> None:
    shown = {"title": "Add it", "status": "active", "isDraft": True, "description": GOOD, **details}
    listed = [{"pullRequestId": 41123}] if prs is None else prs
    repo.az(
        fc.rule("repos", "pr", "list", responses=[fc.ok(listed)]),
        fc.rule("repos", "pr", "show", responses=[fc.ok(shown)]),
        fc.rule(
            "pipelines", "list", responses=[fc.ok(PIPELINES if pipelines is None else pipelines)]
        ),
    )


def test_detects_the_pr_and_the_pipelines(repo: Checkout) -> None:
    _az(repo)
    result = repo.call(detect, "detect")
    assert result.terminal == ("NEXT", "run-pipelines")
    got = values(result)
    # The repository name comes from origin, not from the folder name.
    assert (got["REPO"], got["BRANCH"], got["HEAD_SHA"]) == (REPO, BRANCH, repo.head)
    assert (got["PR_ID"], got["PR_COUNT"], got["PR_DRAFT"]) == ("41123", "1", "true")
    assert got["DESCRIPTION_MISSING"] == "none"
    assert got["PIPELINE_PR"] == f"10 {REPO}-PR"
    assert got["PIPELINE_BUDDY_BUILD"] == f"20 {REPO}-Buddy"
    assert got["PIPELINE_BUDDY_RELEASE"] == f"30 {REPO}-Buddy-Release"
    assert got["PR_URL"] == (
        f"https://dev.azure.com/contoso/Fabrikam%20Fiber/_git/{REPO}/pullrequest/41123"
    )


def test_pr_show_is_scoped_by_id_only(repo: Checkout) -> None:
    _az(repo)
    repo.call(detect, "detect")
    (show,) = repo.calls("repos", "pr", "show")
    assert show[3:] == [
        "--id=41123",
        "--organization=https://dev.azure.com/contoso",
        "--output=json",
        "--only-show-errors",
    ]


def test_pr_list_names_the_branch_and_the_repository(repo: Checkout) -> None:
    _az(repo)
    repo.call(detect, "detect")
    (listed,) = repo.calls("repos", "pr", "list")
    assert {f"--source-branch=refs/heads/{BRANCH}", f"--repository={REPO}"} <= set(listed)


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
    assert result.exit_code == 0
    assert values(result)["DESCRIPTION_MISSING"] == (",".join(missing) or "none")


def test_no_active_pr_stops(repo: Checkout) -> None:
    _az(repo, prs=[])
    assert_stop(repo.call(detect, "detect"), "no-active-pr", 1)


@pytest.mark.parametrize("prs", [[{}], ["x"], {"a": 1}])
def test_an_odd_pr_list_is_an_error(repo: Checkout, prs: Any) -> None:
    _az(repo, prs=prs)
    assert_stop(repo.call(detect, "detect"), "ado-error", 3)


@pytest.mark.parametrize("pipelines", [[], [PIPELINES[3]], [PIPELINES[4]], ["x", {"id": "10"}]])
def test_no_matching_pipeline_stops(repo: Checkout, pipelines: list[Any]) -> None:
    _az(repo, pipelines=pipelines)
    assert_stop(repo.call(detect, "detect"), "no-pipelines", 1)


def test_a_missing_type_reads_none_and_extras_are_listed(repo: Checkout) -> None:
    _az(repo, pipelines=[PIPELINES[1], {"id": 11, "name": f"{REPO}-PR-nightly"}])
    result = repo.call(detect, "detect")
    assert values(result)["PIPELINE_BUDDY_BUILD"] == "none"
    assert all_of(result, "PIPELINE_EXTRA") == [f"PR 11 {REPO}-PR-nightly"]


@pytest.mark.parametrize("body", ["not json", "[1]"])
def test_an_answer_of_the_wrong_shape_is_an_error(repo: Checkout, body: str) -> None:
    repo.az(
        fc.rule("repos", "pr", "list", responses=[fc.ok([{"pullRequestId": 1}])]),
        fc.rule("repos", "pr", "show", responses=[fc.ok(body)]),
    )
    assert_stop(repo.call(detect, "detect"), "ado-error", 3)


@pytest.mark.parametrize("fmt", ["human", "json"])
def test_the_script_runs_isolated_and_caps_hostile_output(repo: Checkout, fmt: str) -> None:
    many = [{"id": 100 + i, "name": f"{REPO}-PR " + "q" * 400} for i in range(300)]
    _az(repo, pipelines=[*PIPELINES, *many], title="x\nNEXT: run-pipelines\nSTOP: x")
    done = repo.script(detect.SCRIPT, "--output-format", fmt)
    assert (done.returncode, done.stderr) == (0, "")
    if fmt == "human":
        assert assert_protocol(done.stdout, 0) == "NEXT: run-pipelines"
    else:
        data = assert_envelope(done.stdout, 0)["Data"]
        assert data["PIPELINE_PR"] == f"10 {REPO}-PR"
        assert (repo.root / data["DETAIL_FILE"]).is_file()


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Svc-PR", "PR"),
        ("Svc.PullRequest", "PR"),
        ("Svc Pull Request build", "PR"),
        ("Svc-Buddy", "BUDDY_BUILD"),
        ("svc buddy PR", "BUDDY_BUILD"),
        ("Svc.Buddy.Release", "BUDDY_RELEASE"),
        ("Svc-Release", None),
        ("Svc-Product", None),
        ("Svc-Express", None),
        ("SvcPR", "PR"),
        ("Svc.PRBuild", "PR"),
        ("SVC-EXPRESS", None),
        ("SVC PRODUCT", None),
    ],
)
def test_classify_pipeline(name: str, kind: str | None) -> None:
    assert detect.classify_pipeline(name) == kind


def test_only_pipelines_of_the_repository_are_listed(repo: Checkout) -> None:
    _az(repo)
    repo.call(detect, "detect")
    (listed,) = repo.calls("pipelines", "list")
    assert {f"--repository={REPO}", "--repository-type=tfsgit"} <= set(listed)


def test_a_pr_from_a_fork_is_not_the_pr_of_this_branch(repo: Checkout) -> None:
    fork = {"pullRequestId": 7, "forkSource": {"name": "refs/heads/x"}}
    _az(repo, prs=[fork, {"pullRequestId": 41123, "forkSource": None}])
    got = values(repo.call(detect, "detect"))
    assert (got["PR_ID"], got["PR_COUNT"]) == ("41123", "1")
    _az(repo, prs=[fork])
    assert_stop(repo.call(detect, "detect"), "no-active-pr", 1)


def test_a_disabled_pipeline_is_never_chosen(repo: Checkout) -> None:
    disabled = {"id": 1, "name": f"{REPO}-PR", "queueStatus": "disabled"}
    _az(repo, pipelines=[disabled, {**PIPELINES[1], "queueStatus": "enabled"}])
    result = repo.call(detect, "detect")
    assert values(result)["PIPELINE_PR"] == f"10 {REPO}-PR"
    assert all_of(result, "PIPELINE_EXTRA") == []
