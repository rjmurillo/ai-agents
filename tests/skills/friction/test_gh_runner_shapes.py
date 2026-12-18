"""gh_runner refuses a reply whose envelope or data has the wrong shape."""

from __future__ import annotations

import json

import pytest

from tests.lib.expectations import expect_equal
from tests.skills.friction.skill_modules import gh_runner


def _reply(text: str) -> gh_runner.Runner:
    return lambda _script, _args: gh_runner.RunResult(0, text, "")


@pytest.mark.parametrize("success", ["false", "true", "yes", 1, 0, None, [], {}])
def test_only_the_boolean_true_is_a_success(success: object) -> None:
    text = json.dumps({"Success": success, "Data": {"applied": True}, "Error": None})
    with pytest.raises(gh_runner.GithubScriptError, match="reported failure") as raised:
        gh_runner.call_json(_reply(text), "set_issue_labels.py", [])
    expect_equal(raised.value.code, gh_runner.EXIT_EXTERNAL)


@pytest.mark.parametrize("data", [None, "ok", 7, ["a"], True])
def test_a_success_needs_data_that_is_an_object(data: object) -> None:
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


def _context(**fields: object) -> gh_runner.Runner:
    data = {"number": 7, "body": "b", **fields}
    return _reply(json.dumps({"Success": True, "Data": data, "Error": None}))


@pytest.mark.parametrize(
    "labels", ["friction:done", None, {"name": "friction"}, [1, 2], ["friction", None], 7]
)
def test_context_labels_must_be_a_list_of_strings(labels: object) -> None:
    runner = _context(state="OPEN", labels=labels)
    with pytest.raises(gh_runner.GithubScriptError, match="labels is not a list of strings"):
        gh_runner.read_context(runner, ["--issue", "7"])


@pytest.mark.parametrize("state", ["open", "MERGED", "", None, 3, ["OPEN"]])
def test_context_state_must_be_open_or_closed(state: object) -> None:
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
