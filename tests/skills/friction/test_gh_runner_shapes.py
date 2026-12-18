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
