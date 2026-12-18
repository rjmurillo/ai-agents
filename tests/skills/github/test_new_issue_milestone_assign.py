"""Tests for new_issue.py passing --milestone to the create call (issue #6033).

The milestone travels in ``gh issue create``, so no issue exists without it and
no post-create edit can fail and orphan the issue. A later label failure still
keeps the created issue number in the output.
"""

import json
from unittest.mock import patch

import pytest

from tests.lib.expectations import expect, expect_equal

from .new_issue_harness import (
    FakeGh,
    _make_proc,
    _run,
    main,
    resolve_repo_fixture,  # noqa: F401  (autouse fixture)
)

MILESTONES = ("api", "repos/owner/repo/milestones")
ARGS = ["--title", "Title", "--source", "human", "--milestone", "v0.7.0"]
LIST_OK = _make_proc(stdout="v0.6.0\nv0.7.0\n")


def _create_call(gh: FakeGh) -> list[str]:
    return gh.find("issue", "create")


def test_check_then_create_with_milestone_in_one_call(capsys, tmp_path, monkeypatch):
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))

    rc, gh = _run(ARGS, FakeGh(extra_routes={MILESTONES: LIST_OK}))

    expect_equal(rc, 0)
    expect_equal(gh.verbs(), [MILESTONES, ("label", "create"), ("issue", "create")])
    expect("--paginate" in gh.find(*MILESTONES), "the milestone lookup is not paginated")
    create = _create_call(gh)
    expect_equal(create[create.index("--milestone") + 1], "v0.7.0")
    expect_equal(create[create.index("--repo") + 1], "owner/repo")
    expect_equal(gh.milestone_edits(), [])
    data = json.loads(capsys.readouterr().out)
    expect_equal((data["Success"], data["Data"]["milestone"]), (True, "v0.7.0"))
    expect(
        "milestone=v0.7.0\n" in out.read_text(encoding="utf-8"), "GITHUB_OUTPUT lacks the milestone"
    )


def test_absent_milestone_leaves_create_without_flag():
    rc, gh = _run(["--title", "Title", "--source", "human"], FakeGh())

    expect_equal(rc, 0)
    expect(
        "--milestone" not in _create_call(gh),
        "the create call carries a milestone nobody asked for",
    )


def test_human_summary_names_milestone(capsys):
    with patch("subprocess.run", side_effect=FakeGh(extra_routes={MILESTONES: LIST_OK})):
        rc = main([*ARGS, "--output-format", "human"])

    expect_equal(rc, 0)
    expect(
        "[milestone v0.7.0]" in capsys.readouterr().out, "the summary does not name the milestone"
    )


def test_labels_apply_after_create_without_a_milestone_edit():
    gh = FakeGh(extra_routes={MILESTONES: LIST_OK})

    rc, gh = _run([*ARGS, "--labels", "bug"], gh)

    expect_equal(rc, 0)
    edits = [c for c in gh.calls if c[1:3] == ["issue", "edit"]]
    expect_equal(len(edits), 1)
    expect("--add-label" in edits[0], "the one edit is not the label edit")
    expect("--milestone" in _create_call(gh), "the create call has no milestone")
    expect_equal(gh.milestone_edits(), [])


def test_label_failure_after_create_keeps_issue_number_and_milestone(capsys):
    gh = FakeGh(
        issue_edit=_make_proc(returncode=1, stderr="label boom"),
        extra_routes={MILESTONES: LIST_OK},
    )

    rc, gh = _run([*ARGS, "--labels", "bug"], gh)

    expect_equal(rc, 3)
    expect("--milestone" in _create_call(gh), "the create call has no milestone")
    data = json.loads(capsys.readouterr().out)
    expect_equal(data["Data"]["issue_number"], 42)
    expect(data["Data"]["url"].endswith("/issues/42"), "the envelope lacks the issue url")


@pytest.mark.parametrize(
    ("create_route", "code", "error_type"),
    [
        (_make_proc(returncode=1, stderr="milestone gone"), 3, "ApiError"),
        (_make_proc(returncode=1, stderr="authentication required"), 4, "AuthError"),
    ],
    ids=["create-fails", "create-auth-fails"],
)
def test_create_failure_with_milestone_makes_no_issue_number(
    capsys, create_route, code, error_type
):
    gh = FakeGh(issue_create=create_route, extra_routes={MILESTONES: LIST_OK})

    rc, gh = _run(ARGS, gh)

    expect_equal(rc, code)
    data = json.loads(capsys.readouterr().out)
    expect_equal(data["Error"]["Type"], error_type)
    expect("issue_number" not in (data["Data"] or {}), "a failed create published an issue number")
    expect(
        [c for c in gh.calls if c[1:3] == ["issue", "edit"]] == [],
        "a milestone edit ran after a failed create",
    )
