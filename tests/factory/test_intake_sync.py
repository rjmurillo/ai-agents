"""``intake-sync`` and ``mark-attempted``: label state that another agent can act on."""

from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_github as github
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_OK,
    Issue,
    Json,
    JsonObject,
    LoopError,
)
from tests.factory import judge_fixtures
from tests.factory.factory_helpers import (
    ATTEMPTED_LABEL,
    REAL_CONFIG,
    check_contains,
    check_equal,
    check_flag,
    issue,
    printed,
)

LABELS = REAL_CONFIG["state_labels"]
NEEDS = LABELS["needs_format"]
BELOW = LABELS["below_threshold"]
UNMEASURED = LABELS["unmeasured"]
AUDIT_BODY = "Friction class: `eval-practice`. Source: `audit`.\n\n## Gap\n- Not covered.\n"
BELOW_BODY = (
    "Friction class: `agent-tool`. Source: `transcripts`.\n\n## Measured cost\n\n"
    "- 8 failed_tool_calls (w)\n\n## Evidence\n\n- sessions: 7 (w)\n- failed_tool_calls: 8 (w)\n"
)
READY_BODY = "Failed runs: 20\nRetries: 1"
LABEL = "friction:needs-format"


class Calls:
    """Record the label and comment calls the command makes."""

    def __init__(self) -> None:
        self.log: list[tuple[str, int, str]] = []


def _labeled(number: int, body: str, *names: str, author_association: str = "OWNER") -> Issue:
    labels = cast("Json", [{"name": name} for name in names])
    return issue(number, body, labels=labels, author_association=author_association)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    seen = Calls()
    monkeypatch.setattr(github, "resolve_repo_params", lambda: SimpleNamespace(owner="o", repo="r"))
    monkeypatch.setattr(
        github, "add_labels", lambda _o, _r, n, labels: seen.log.append(("add", n, labels[0]))
    )
    monkeypatch.setattr(
        github, "remove_label", lambda _o, _r, n, label: seen.log.append(("remove", n, label))
    )
    monkeypatch.setattr(
        github, "post_comment", lambda _o, _r, n, body: seen.log.append(("comment", n, body))
    )
    return seen


@pytest.fixture(autouse=True)
def _no_bot_label(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(github, "bot_set_labels", lambda _o, _r, _n: set())
    monkeypatch.setattr(github, "fetch_issue", lambda _o, _r, n: _labeled(n, READY_BODY))


def _serve(monkeypatch: pytest.MonkeyPatch, issues: list[Issue]) -> None:
    monkeypatch.setattr(github, "fetch_issues", lambda _o, _r, _label, _state: issues)


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> dict[str, Json]:
    check_equal(cli.main(argv), EXIT_OK, "exit code")
    return printed(capsys)


def _actions(out: dict[str, Json]) -> list[JsonObject]:
    return cast("list[JsonObject]", out["actions"])


# Planning.


def test_a_dry_run_plans_the_needs_format_label_and_changes_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    _serve(monkeypatch, [_labeled(8200, AUDIT_BODY, "friction")])
    out = _run(["intake-sync", "--dry-run"], capsys)
    (action,) = _actions(out)
    check_equal([action["issue"], action["action"], action["label"]], [8200, "add", NEEDS], "plan")
    check_flag(action["applied"], "applied", expected=False)
    check_contains(
        cast("str", action["comment"]),
        "## Evidence: failed_runs (or sessions, scored_sessions)",
        "## Measured cost: a line with a known unit",
    )
    check_equal(calls.log, [], "calls")


def test_a_dry_run_plans_the_below_threshold_comment_with_count_and_gate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    _serve(monkeypatch, [_labeled(8189, BELOW_BODY, "friction")])
    (action,) = _actions(_run(["intake-sync", "--dry-run"], capsys))
    check_equal([action["action"], action["label"]], ["add", BELOW], "plan")
    check_contains(
        cast("str", action["comment"]),
        "Failed runs: 7",
        "no run total in the body",
        "10 failed runs",
        "5 runs or more with a failure rate of 50% or more",
    )
    check_equal(calls.log, [], "calls")


@pytest.mark.usefixtures("calls")
def test_the_below_threshold_comment_gives_the_rate_when_the_total_is_known(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    body = BELOW_BODY.replace("- sessions: 7 (w)", "- sessions: 3 (w)\n- total_runs: 10 (w)")
    _serve(monkeypatch, [_labeled(1, body, "friction")])
    (action,) = _actions(_run(["intake-sync", "--dry-run"], capsys))
    check_contains(cast("str", action["comment"]), "3 of 10 runs failed (30%)")


@pytest.mark.usefixtures("calls")
def test_a_label_that_matches_the_status_plans_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _serve(monkeypatch, [_labeled(1, AUDIT_BODY, NEEDS), _labeled(2, BELOW_BODY, BELOW)])
    check_equal(_actions(_run(["intake-sync", "--dry-run"], capsys)), [], "actions")


@pytest.mark.usefixtures("calls")
def test_a_stale_label_is_planned_for_removal_without_a_comment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _serve(monkeypatch, [_labeled(1, READY_BODY, NEEDS, BELOW)])
    actions = _actions(_run(["intake-sync", "--dry-run"], capsys))
    check_equal(
        [(a["action"], a["label"], a["comment"]) for a in actions],
        [("remove", NEEDS, None), ("remove", BELOW, None)],
        "plan",
    )


@pytest.mark.usefixtures("calls")
def test_a_status_change_swaps_the_label(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _serve(monkeypatch, [_labeled(1, BELOW_BODY, NEEDS)])
    actions = _actions(_run(["intake-sync", "--dry-run"], capsys))
    check_equal(
        [(a["action"], a["label"]) for a in actions], [("remove", NEEDS), ("add", BELOW)], "plan"
    )


# Never touched.


def test_attempted_and_unmeasured_labels_that_no_bot_set_are_never_touched(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    issues = [
        _labeled(1, READY_BODY, ATTEMPTED_LABEL, NEEDS),
        _labeled(2, AUDIT_BODY, UNMEASURED),
        _labeled(3, judge_fixtures.RED_WORKFLOW, ATTEMPTED_LABEL, UNMEASURED),
    ]
    _serve(monkeypatch, issues)
    actions = _actions(_run(["intake-sync"], capsys))
    check_equal([(a["issue"], a["label"]) for a in actions], [(1, NEEDS)], "actions")
    check_equal(calls.log, [("remove", 1, NEEDS)], "calls")


def test_an_untrusted_issue_is_skipped(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    _serve(monkeypatch, [_labeled(1, AUDIT_BODY, author_association="NONE")])
    check_equal(_actions(_run(["intake-sync"], capsys)), [], "actions")
    check_equal(calls.log, [], "calls")


# Applying.


def test_an_add_posts_one_comment_then_sets_the_label(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    _serve(monkeypatch, [_labeled(8200, AUDIT_BODY, "friction")])
    out = _run(["intake-sync"], capsys)
    check_equal([kind for kind, _, _ in calls.log], ["comment", "add"], "order")
    check_equal(calls.log[1], ("add", 8200, NEEDS), "label call")
    check_flag(_actions(out)[0]["applied"], "applied", expected=True)
    check_flag(out["dry_run"], "dry run", expected=False)


def test_a_second_run_with_the_label_in_place_posts_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    _serve(monkeypatch, [_labeled(8200, AUDIT_BODY, "friction")])
    _run(["intake-sync"], capsys)
    calls.log.clear()
    _serve(monkeypatch, [_labeled(8200, AUDIT_BODY, "friction", NEEDS)])
    _run(["intake-sync"], capsys)
    check_equal(calls.log, [], "calls")


def test_a_removal_posts_no_comment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    _serve(monkeypatch, [_labeled(1, READY_BODY, BELOW)])
    _run(["intake-sync"], capsys)
    check_equal(calls.log, [("remove", 1, BELOW)], "calls")


@pytest.mark.parametrize(
    ("body", "label"), [(AUDIT_BODY, NEEDS), (BELOW_BODY, BELOW)], ids=["needs-format", "below"]
)
def test_a_failed_comment_leaves_no_label_and_the_next_plan_retries(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    calls: Calls,
    body: str,
    label: str,
) -> None:
    def fail(_o: str, _r: str, _n: int, _body: str) -> None:
        raise LoopError(EXIT_EXTERNAL, "comment failed")

    _serve(monkeypatch, [_labeled(8200, body, "friction")])
    monkeypatch.setattr(github, "post_comment", fail)
    check_equal(cli.main(["intake-sync"]), EXIT_EXTERNAL, "exit code")
    capsys.readouterr()
    check_equal(calls.log, [], "no label was added")
    out = _run(["intake-sync", "--dry-run"], capsys)
    planned = [(a["action"], a["label"]) for a in _actions(out)]
    check_equal(planned, [("add", label)], "the next plan adds the label again")


# mark-attempted.


def test_mark_attempted_adds_the_attempted_label(
    capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    out = _run(["mark-attempted", "--issue", "8181"], capsys)
    check_equal(calls.log, [("add", 8181, ATTEMPTED_LABEL)], "calls")
    check_flag(_actions(out)[0]["applied"], "applied", expected=True)


def test_mark_attempted_dry_run_changes_nothing(
    capsys: pytest.CaptureFixture[str], calls: Calls
) -> None:
    out = _run(["mark-attempted", "--issue", "8181", "--dry-run"], capsys)
    check_equal(calls.log, [], "calls")
    check_equal(
        [out["dry_run"], _actions(out)[0]["label"], _actions(out)[0]["applied"]],
        [True, ATTEMPTED_LABEL, False],
        "plan",
    )


@pytest.mark.parametrize("value", ["0", "-3", "abc"])
def test_mark_attempted_needs_a_real_issue_number(
    capsys: pytest.CaptureFixture[str], value: str
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["mark-attempted", "--issue", value])
    check_equal(stopped.value.code, EXIT_CONFIG, "exit code")
    check_flag("issue" in capsys.readouterr().err, "message", expected=True)


# The GitHub helpers.


def test_the_label_helpers_call_the_rest_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def record_call(args: list[str]) -> Json:
        seen.append(args)
        return []

    monkeypatch.setattr(github, "gh_call", record_call)
    github.add_labels("o", "r", 5, [LABEL])
    github.remove_label("o", "r", 5, LABEL)
    check_equal(
        seen,
        [
            ["api", "repos/o/r/issues/5/labels", "-X", "POST", "-f", f"labels[]={LABEL}"],
            ["api", "repos/o/r/issues/5/labels/friction%3Aneeds-format", "-X", "DELETE"],
        ],
        "gh calls",
    )
