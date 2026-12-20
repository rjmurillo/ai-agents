"""gh_runner refuses a reply whose envelope or data has the wrong shape."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect_equal
from tests.skills.friction.skill_modules import gh_runner

if TYPE_CHECKING:
    from collections.abc import Sequence


def _reply(text: str) -> gh_runner.Runner:
    return lambda _script, _args: gh_runner.RunResult(0, text, "")


@pytest.mark.parametrize("success", ["false", "true", "yes", 1, 0, None, [], {}])
def test_only_the_boolean_true_is_a_success(success: gh_runner.JsonValue) -> None:
    text = json.dumps({"Success": success, "Data": {"applied": True}, "Error": None})
    with pytest.raises(gh_runner.GithubScriptError, match="reported failure") as raised:
        gh_runner.call_json(_reply(text), "set_issue_labels.py", [])
    expect_equal(raised.value.code, gh_runner.EXIT_EXTERNAL)


@pytest.mark.parametrize("data", [None, "ok", 7, ["a"], True])
def test_a_success_needs_data_that_is_an_object(data: gh_runner.JsonValue) -> None:
    text = json.dumps({"Success": True, "Data": data, "Error": None})
    with pytest.raises(gh_runner.GithubScriptError, match="not an object"):
        gh_runner.call_json(_reply(text), "set_issue_labels.py", [])


def test_a_set_labels_reply_that_says_success_false_is_not_an_update() -> None:
    runner = _reply(json.dumps({"Success": "false", "Data": {}, "Error": None}))
    with pytest.raises(gh_runner.GithubScriptError):
        gh_runner.set_labels(runner, 42, ["friction"], [])


def test_a_well_formed_success_still_returns_its_data() -> None:
    text = json.dumps({"Success": True, "Data": {"applied": True}, "Error": None})
    expect_equal(gh_runner.call_json(_reply(text), "x.py", []), {"applied": True})


def _context(**fields: gh_runner.JsonValue) -> gh_runner.Runner:
    data = {"number": 7, "body": "b", **fields}
    return _reply(json.dumps({"Success": True, "Data": data, "Error": None}))


@pytest.mark.parametrize(
    "labels", ["friction:done", None, {"name": "friction"}, [1, 2], ["friction", None], 7]
)
def test_context_labels_must_be_a_list_of_strings(labels: gh_runner.JsonValue) -> None:
    runner = _context(state="OPEN", labels=labels)
    with pytest.raises(gh_runner.GithubScriptError, match="labels is not a list of strings"):
        gh_runner.read_context(runner, ["--issue", "7"])


@pytest.mark.parametrize("state", ["open", "MERGED", "", None, 3, ["OPEN"]])
def test_context_state_must_be_open_or_closed(state: gh_runner.JsonValue) -> None:
    runner = _context(state=state, labels=["friction"])
    with pytest.raises(gh_runner.GithubScriptError, match="state is not OPEN or CLOSED"):
        gh_runner.read_context(runner, ["--issue", "7"])


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_a_well_formed_context_still_reads(state: str) -> None:
    runner = _context(state=state, labels=["friction", "friction:attempted"])
    expect_equal(
        gh_runner.read_context(runner, ["--issue", "7"]),
        gh_runner.IssueContext(["friction", "friction:attempted"], state),
    )


def _relationships(**fields: gh_runner.JsonValue) -> gh_runner.Runner:
    data = {"blocked_by": [], "parent": None, **fields}
    return _reply(json.dumps({"Success": True, "Data": data, "Error": None}))


def _read(**fields: gh_runner.JsonValue) -> gh_runner.Relationships:
    return gh_runner.read_relationships(_relationships(**fields), ["--issue", "7"])


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"blocked_by": {}}, "blocked_by is not a list"),
        ({"blocked_by": None}, "blocked_by is not a list"),
        ({"blocked_by": "5"}, "blocked_by is not a list"),
        ({"blocked_by": [5]}, "blocker is not an object"),
        ({"blocked_by": [{"number": 5}]}, "blocker state is not OPEN or CLOSED"),
        ({"blocked_by": [{"number": 5, "state": "open"}]}, "blocker state"),
        ({"blocked_by": [{"number": 5, "state": ["OPEN"]}]}, "blocker state"),
        ({"blocked_by": [{"number": True, "state": "OPEN"}]}, "blocker number"),
        ({"blocked_by": [{"number": 5.9, "state": "OPEN"}]}, "blocker number"),
        ({"blocked_by": [{"number": "5", "state": "OPEN"}]}, "blocker number"),
        ({"blocked_by": [{"number": 0, "state": "OPEN"}]}, "blocker number"),
        ({"blocked_by": [{"number": -3, "state": "OPEN"}]}, "blocker number"),
        ({"blocked_by_total": True}, "blocked_by_total"),
        ({"blocked_by_total": -1}, "blocked_by_total"),
        ({"blocked_by_total": 1.5}, "blocked_by_total"),
        ({"blocked_by_total": "0"}, "blocked_by_total"),
        ({"parent": "9"}, "parent is not an object"),
        ({"parent": {"number": True}}, "parent number"),
        ({"parent": {"number": 9.5}}, "parent number"),
        ({"parent": {"number": 0}}, "parent number"),
        ({"parent": {}}, "parent number"),
    ],
)
def test_malformed_relationship_data_is_refused(
    fields: dict[str, gh_runner.JsonValue], message: str
) -> None:
    with pytest.raises(gh_runner.GithubScriptError, match=message) as raised:
        _read(**fields)
    expect_equal(raised.value.code, gh_runner.EXIT_EXTERNAL)


def test_a_well_formed_relationship_reply_still_reads() -> None:
    found = _read(
        blocked_by=[{"number": 5, "state": "OPEN"}, {"number": 6, "state": "CLOSED"}],
        blocked_by_total=2,
        parent={"number": 9},
    )
    expect_equal(
        found,
        gh_runner.Relationships(
            [gh_runner.Relation(5, "OPEN"), gh_runner.Relation(6, "CLOSED")], 9
        ),
    )
    expect_equal(_read(blocked_by_total=0), gh_runner.Relationships([], None))


@pytest.mark.parametrize("number", [True, 4.5, "42", 0, -2, None])
def test_a_created_issue_number_must_be_a_positive_whole_number(
    number: gh_runner.JsonValue,
) -> None:
    text = json.dumps({"Success": True, "Data": {"number": number}, "Error": None})
    with pytest.raises(gh_runner.GithubScriptError, match="created issue number"):
        gh_runner.create_issue(_reply(text), ["--title", "T"])


def test_an_integer_past_the_decoder_digit_limit_is_an_external_failure() -> None:
    # json.loads raises a plain ValueError, not JSONDecodeError, for this token.
    text = '{"Success": true, "Data": {"number": ' + "9" * 5000 + "}}"
    with pytest.raises(gh_runner.GithubScriptError, match="no usable envelope") as raised:
        gh_runner.call_json(_reply(text), "set_issue_labels.py", [])
    expect_equal(raised.value.code, gh_runner.EXIT_EXTERNAL)


def test_a_failed_create_with_an_oversized_number_names_no_existing_issue() -> None:
    text = '{"Success": false, "Data": {"existing_issue": {"number": ' + "9" * 5000 + "}}}"

    def runner(_script: str, _args: Sequence[str]) -> gh_runner.RunResult:
        return gh_runner.RunResult(3, text, "timeout")

    with pytest.raises(gh_runner.CreateFailedError) as raised:
        gh_runner.create_issue(runner, [])
    expect_equal((raised.value.existing, raised.value.code), (None, gh_runner.EXIT_EXTERNAL))
