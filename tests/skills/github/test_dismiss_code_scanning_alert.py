"""Cover the code-scanning dismissal command's mutation boundary."""

import json
from unittest.mock import Mock

import dismiss_code_scanning_alert as command
import pytest

ENDPOINT = "repos/example/project/code-scanning/alerts/200"
COMMENT = "The reported value is a list of source paths."
PAYLOAD = {"state": "dismissed", "dismissed_reason": "false positive", "dismissed_comment": COMMENT}


@pytest.fixture
def github(monkeypatch):
    client = Mock()
    client.rest_get.return_value = {"number": 200, "state": "open"}
    client.rest_patch.return_value = {"number": 200, **PAYLOAD}
    monkeypatch.setattr(command, "GhCliClient", lambda: client)
    monkeypatch.setattr(command, "assert_gh_authenticated", Mock())
    return client


def run(*flags, comment=COMMENT, number="200"):
    return command.main(
        [
            "--owner",
            "example",
            "--repo",
            "project",
            "--alert-number",
            number,
            "--reason",
            "false positive",
            "--comment",
            comment,
            "--output-format",
            "json",
            *flags,
        ]
    )


def test_dry_run_reads_exact_alert_without_updating(github, capsys):
    assert run("--dry-run") == 0
    github.rest_get.assert_called_once_with(ENDPOINT)
    github.rest_patch.assert_not_called()
    assert json.loads(capsys.readouterr().out)["Data"]["outcome"] == "would_dismiss"


def test_saves_evidence_then_reports_verified_dismissal(github, capsys):
    assert run() == 0
    github.rest_patch.assert_called_once_with(ENDPOINT, PAYLOAD)
    assert json.loads(capsys.readouterr().out)["Data"]["outcome"] == "dismissed"


@pytest.mark.parametrize(
    ("comment", "number"), [("\t\n", "200"), ("x" * 281, "200"), (COMMENT, "0")]
)
def test_invalid_input_never_contacts_github(github, comment, number):
    assert run(comment=comment, number=number) == 1
    assert github.mock_calls == []
    command.assert_gh_authenticated.assert_not_called()


@pytest.mark.parametrize("state", ["fixed", "dismissed"])
def test_other_states_do_not_overwrite_the_alert(github, state):
    github.rest_get.return_value = {"number": 200, "state": state, "dismissed_reason": "won't fix"}
    assert run() == 1
    github.rest_patch.assert_not_called()


def test_retry_with_identical_audit_record_is_a_noop(github, capsys):
    github.rest_get.return_value = {"number": 200, **PAYLOAD}
    assert run() == 0
    github.rest_patch.assert_not_called()
    assert json.loads(capsys.readouterr().out)["Data"]["outcome"] == "already_dismissed"


def test_get_with_different_alert_number_prevents_update(github):
    github.rest_get.return_value = {"number": 201, "state": "open"}
    assert run() == 3
    github.rest_patch.assert_not_called()


@pytest.mark.parametrize(
    "response",
    [
        [],
        {"number": 201, **PAYLOAD},
        {"number": 200.0, **PAYLOAD},
        {"number": 200, "state": "open"},
    ],
)
def test_patch_must_confirm_the_requested_dismissal(github, response):
    github.rest_patch.return_value = response
    assert run() == 3


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Forbidden (HTTP 403)", 4),
        ("Unauthorized (HTTP 401)", 4),
        ("API rate limit exceeded (HTTP 403)", 3),
    ],
)
def test_classifies_api_refusal(github, message, expected):
    github.rest_patch.side_effect = RuntimeError(message)
    assert run() == expected
