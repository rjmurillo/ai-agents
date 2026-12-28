"""A BLOCKED merge state names only the cause the payload shows (issue #7817).

GitHub reports ``mergeStateStatus: BLOCKED`` while a required check still runs.
The script used to add "missing review decision or unmet protection rule" to
every BLOCKED verdict, so a running check read as a gate that needs a human.

Checks use ``pytest.fail`` through ``_check`` so the anti-slop S101 count does
not grow.
"""

from __future__ import annotations

import json
from unittest.mock import Mock, patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.test_change_request_reviews import HEAD, review_node
from tests.test_test_pr_merge_ready import (
    _add_failed_required_check,
    _add_unresolved_thread,
    _clean_pr_in_state,
    _mod,
    check_merge_readiness,
    main,
)

_PENDING = "1 required CI check(s) pending: Run Python Tests"
_FAILED = "1 required CI check(s) failed: required-thing"
_THREAD = "1 unresolved review thread(s)"
_CHANGES = "A reviewer requested changes (review decision CHANGES_REQUESTED)"
_REVIEW = "A required review is missing (review decision REVIEW_REQUIRED)"
_UNKNOWN = "Merge state is BLOCKED and this run did not confirm the cause. Run why_pr_blocked.py"
_OPTIONAL = "1 non-required check(s) failed without disposition: lint"
_NO_RULESET = "Failed to read required checks from branch ruleset for 'main'"


@pytest.fixture(autouse=True)
def ruleset(monkeypatch: pytest.MonkeyPatch) -> Mock:
    lookup = Mock(return_value=[])
    monkeypatch.setattr(_mod, "fetch_ruleset_required_contexts", lookup)
    monkeypatch.setattr(_mod, "_evaluate_baseline", Mock(return_value="fresh"))
    return lookup


def _check(actual: tuple, expected: tuple) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


# An otherwise clean PR in `state`, plus the named kinds of open work.
def _payload(
    *work: str, state: str = "BLOCKED", decision: str | None = None, draft: bool = False
) -> dict:
    pr_data = _clean_pr_in_state(state)
    node = pr_data["repository"]["pullRequest"]
    node.update(reviewDecision=decision, isDraft=draft)
    # Each kind of check work is the failed-check row with the named fields changed.
    for kind, name, changes in (
        ("pending", "Run Python Tests", {"status": "IN_PROGRESS", "conclusion": None}),
        ("failed", "required-thing", {}),
        ("optional-failed", "lint", {"isRequired": False}),
    ):
        if kind in work:
            _add_failed_required_check(pr_data, name=name)
            match node["commits"]["nodes"]:
                case [{"commit": {"statusCheckRollup": {"contexts": {"nodes": [*_, row]}}}}]:
                    row.update(changes)
    if "conflict" in work:
        node["mergeable"] = "CONFLICTING"
    if "thread" in work:
        _add_unresolved_thread(pr_data)
    return pr_data


def _verdict(pr_data: dict, **flags: bool) -> tuple[list[str], bool]:
    with patch("test_pr_merge_ready.gh_graphql", return_value=pr_data):
        result = check_merge_readiness("o", "r", 42, **flags)
    return result["Reasons"], result["CanMerge"]


@pytest.mark.parametrize(
    ("pr_data", "expected"),
    [
        pytest.param(_payload("pending"), [_PENDING], id="pending-check"),
        pytest.param(_payload("failed"), [_FAILED], id="failed-check"),
        pytest.param(_payload("thread"), [_THREAD, _UNKNOWN], id="open-thread"),
        pytest.param(_payload("pending", "thread"), [_THREAD, _PENDING], id="pending-and-thread"),
        pytest.param(_payload(draft=True), ["PR is in draft state"], id="draft"),
        pytest.param(_payload("conflict"), ["PR has merge conflicts"], id="conflict"),
        pytest.param(
            _payload("optional-failed"), [_UNKNOWN, _OPTIONAL], id="optional-check-is-no-cause"
        ),
        pytest.param(
            _payload(decision="CHANGES_REQUESTED"), [_CHANGES, _UNKNOWN], id="changes-requested"
        ),
        pytest.param(
            _payload("pending", decision="CHANGES_REQUESTED"),
            [_PENDING, _CHANGES],
            id="pending-and-changes-requested",
        ),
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
    _check(_verdict(pr_data), (expected, not expected))


def test_a_required_check_that_has_not_reported_is_the_only_reason(ruleset):
    """The ruleset names the check, and the rollup has no row for it yet."""
    ruleset.return_value = ["Run Python Tests"]

    _check(_verdict(_payload()), ([_PENDING], False))


@pytest.mark.parametrize(
    ("work", "flags"),
    [("pending", {"ignore_ci": True}), ("thread", {"ignore_threads": True})],
)
def test_ignored_work_leaves_the_cause_unknown_and_still_blocks(work, flags):
    """A skipped gate is not read, so BLOCKED must keep a reason of its own."""
    _check(_verdict(_payload(work), **flags), ([_UNKNOWN], False))


def test_a_failed_ruleset_lookup_on_a_blocked_pr_still_exits_1(ruleset, capsys):
    """Exit 3 invites a retry; BLOCKED is a definite block, so exit 1 stands."""
    ruleset.return_value = None
    with (
        patch("test_pr_merge_ready.assert_gh_authenticated"),
        patch(
            "test_pr_merge_ready.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")
        ),
        patch("test_pr_merge_ready.gh_graphql", return_value=_payload()),
    ):
        exit_code = main(["--pull-request", "42"])

    reasons = json.loads(capsys.readouterr().out)["Reasons"]
    _check((exit_code, reasons), (1, [_NO_RULESET, _UNKNOWN]))


def test_the_query_reads_the_review_decision():
    with patch("test_pr_merge_ready.gh_graphql", return_value=_payload()) as graphql:
        check_merge_readiness("o", "r", 42)

    (query, *_), _ = graphql.call_args
    _check((query.count("reviewDecision"),), (1,))


def _reviewed(decision: str | None, *reviews: dict) -> dict:
    pr_data = _payload(decision=decision)
    pr_data["repository"]["pullRequest"].update(
        headRefOid=HEAD, latestOpinionatedReviews={"nodes": list(reviews)}
    )
    return pr_data


_NAMED = (
    f"{_CHANGES}: coderabbitai[bot] review 6094621176 on 9def445636 (stale: head moved past it)"
)
_HUMAN = f"{_CHANGES}: octocat review 7 on e28f64baf5 (fresh: on the current head)"
_NEXT_STEP = ". Run detect_stale_bot_review.py for the next step"


@pytest.mark.parametrize(
    ("pr_data", "expected"),
    [
        pytest.param(
            _reviewed("CHANGES_REQUESTED", review_node()),
            [_NAMED + _NEXT_STEP, _UNKNOWN],
            id="stale-bot",
        ),
        pytest.param(
            _reviewed(
                "CHANGES_REQUESTED",
                review_node(login="octocat", kind="User", commit=HEAD, review_id="7"),
            ),
            [_HUMAN, _UNKNOWN],
            id="human-has-no-bot-step",
        ),
        pytest.param(_reviewed("CHANGES_REQUESTED"), [_CHANGES, _UNKNOWN], id="none-listed"),
        pytest.param(_reviewed("APPROVED", review_node("APPROVED")), [_UNKNOWN], id="approved"),
        pytest.param(_reviewed(None, review_node("COMMENTED")), [_UNKNOWN], id="commented"),
    ],
)
def test_a_change_request_names_the_review(pr_data: dict, expected: list[str]) -> None:
    _check(_verdict(pr_data), (expected, False))


def test_the_query_asks_for_the_latest_deciding_reviews() -> None:
    wanted = "latestOpinionatedReviews(first: 100)"
    _check((wanted in _mod._MERGE_READY_QUERY,), (True,))
