"""A BLOCKED merge state names only the cause the payload shows (issue #7817).

GitHub reports ``mergeStateStatus: BLOCKED`` while a required check still runs.
The script used to add "missing review decision or unmet protection rule" to
every BLOCKED verdict, so a running check read as a gate that needs a human.
"""

from __future__ import annotations

import json
from unittest.mock import Mock, patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.test_test_pr_merge_ready import (
    _OPEN_PR,
    _add_failed_required_check,
    _add_unresolved_thread,
    _mod,
    check_merge_readiness,
    main,
)

_PENDING = "1 required CI check(s) pending: Run Python Tests"
_FAILED = "1 required CI check(s) failed: required-thing"
_THREAD = "1 unresolved review thread(s)"
_CHANGES = "A reviewer requested changes (review decision CHANGES_REQUESTED)"
_REVIEW = "A required review is missing (review decision REVIEW_REQUIRED)"
_UNKNOWN = "Merge state is BLOCKED and this run did not identify the cause. Run why_pr_blocked.py"
_OPTIONAL = "1 non-required check(s) failed without disposition: lint"
_NO_RULESET = "Failed to read required checks from branch ruleset for 'main'"


@pytest.fixture(autouse=True)
def _stub_lookups(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_mod, "fetch_ruleset_required_contexts", lambda *args, **kwargs: [])
    monkeypatch.setattr(_mod, "_evaluate_baseline", Mock(return_value="fresh"))


def _payload(
    *work: str, state: str = "BLOCKED", decision: str | None = None, draft: bool = False
) -> dict:
    """An otherwise clean PR in ``state``, plus the named kinds of open work."""
    pr_data = json.loads(json.dumps(_OPEN_PR))
    node = pr_data["repository"]["pullRequest"]
    node.update(mergeStateStatus=state, reviewDecision=decision, isDraft=draft)
    if "pending" in work:
        rollup = node["commits"]["nodes"][0]["commit"]["statusCheckRollup"]
        rollup["contexts"]["nodes"].append(
            {
                "__typename": "CheckRun",
                "name": "Run Python Tests",
                "status": "IN_PROGRESS",
                "conclusion": None,
                "isRequired": True,
            }
        )
    if "failed" in work:
        _add_failed_required_check(pr_data)
    if "optional-failed" in work:
        _add_failed_required_check(pr_data, name="lint")
        rollup = node["commits"]["nodes"][0]["commit"]["statusCheckRollup"]
        rollup["contexts"]["nodes"][-1]["isRequired"] = False
    if "conflict" in work:
        node["mergeable"] = "CONFLICTING"
    if "thread" in work:
        _add_unresolved_thread(pr_data)
    return pr_data


def _readiness(pr_data: dict, **kwargs) -> dict:
    with patch("test_pr_merge_ready.gh_graphql", return_value=pr_data):
        return check_merge_readiness("o", "r", 42, **kwargs)


@pytest.mark.parametrize(
    ("pr_data", "expected"),
    [
        pytest.param(_payload("pending"), [_PENDING], id="pending-check"),
        pytest.param(_payload("failed"), [_FAILED], id="failed-check"),
        pytest.param(_payload("thread"), [_THREAD], id="open-thread"),
        pytest.param(_payload("pending", "thread"), [_THREAD, _PENDING], id="pending-and-thread"),
        pytest.param(_payload(draft=True), ["PR is in draft state"], id="draft"),
        pytest.param(_payload("conflict"), ["PR has merge conflicts"], id="conflict"),
        pytest.param(
            _payload("optional-failed"), [_UNKNOWN, _OPTIONAL], id="optional-check-is-no-cause"
        ),
        pytest.param(_payload(decision="CHANGES_REQUESTED"), [_CHANGES], id="changes-requested"),
        pytest.param(_payload(decision="REVIEW_REQUIRED"), [_REVIEW], id="review-required"),
        pytest.param(
            _payload("pending", decision="REVIEW_REQUIRED"),
            [_PENDING, _REVIEW],
            id="pending-and-review-required",
        ),
        pytest.param(_payload(), [_UNKNOWN], id="no-visible-cause"),
        pytest.param(_payload(decision="APPROVED"), [_UNKNOWN], id="approved-no-visible-cause"),
        pytest.param(_payload(state="CLEAN"), [], id="clean"),
        pytest.param(
            _payload(state="CLEAN", decision="CHANGES_REQUESTED"), [], id="clean-ignores-decision"
        ),
    ],
)
def test_reasons_name_only_the_cause_the_payload_shows(pr_data, expected):
    result = _readiness(pr_data)

    assert result["Reasons"] == expected
    assert result["CanMerge"] is (not expected)


def test_a_required_check_that_has_not_reported_is_the_only_reason(monkeypatch):
    """The ruleset names the check, and the rollup has no row for it yet."""
    monkeypatch.setattr(
        _mod, "fetch_ruleset_required_contexts", lambda *args, **kwargs: ["Run Python Tests"]
    )

    assert _readiness(_payload())["Reasons"] == [_PENDING]


@pytest.mark.parametrize(
    ("work", "flags"),
    [("pending", {"ignore_ci": True}), ("thread", {"ignore_threads": True})],
)
def test_ignored_work_leaves_the_cause_unknown_and_still_blocks(work, flags):
    """A skipped gate is not read, so BLOCKED must keep a reason of its own."""
    result = _readiness(_payload(work), **flags)

    assert result["Reasons"] == [_UNKNOWN]
    assert result["CanMerge"] is False


def test_a_failed_ruleset_lookup_on_a_blocked_pr_still_exits_1(monkeypatch, capsys):
    """Exit 3 invites a retry; BLOCKED is a definite block, so exit 1 stands."""
    monkeypatch.setattr(_mod, "fetch_ruleset_required_contexts", lambda *args, **kwargs: None)
    with (
        patch("test_pr_merge_ready.assert_gh_authenticated"),
        patch(
            "test_pr_merge_ready.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")
        ),
        patch("test_pr_merge_ready.gh_graphql", return_value=_payload()),
    ):
        exit_code = main(["--pull-request", "42"])

    assert exit_code == 1
    assert json.loads(capsys.readouterr().out)["Reasons"] == [_NO_RULESET, _UNKNOWN]


def test_the_query_reads_the_review_decision():
    assert "reviewDecision" in _mod._MERGE_READY_QUERY
