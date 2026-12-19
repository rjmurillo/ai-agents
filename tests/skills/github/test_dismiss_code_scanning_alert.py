"""Cover the code-scanning dismissal command's mutation boundary."""

import json
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, patch

import dismiss_code_scanning_alert as command
import pytest

ENDPOINT = "repos/example/project/code-scanning/alerts/200"
COMMENT = "The reported value is a list of source paths."
PAYLOAD = {
    "state": "dismissed",
    "dismissed_reason": "false positive",
    "dismissed_comment": COMMENT,
}


def require_equal(actual, expected):
    if actual != expected:
        pytest.fail(f"Expected {expected!r}, got {actual!r}")


class TestDismissCodeScanningAlert(TestCase):
    def setUp(self):
        self.github = Mock()
        self.github.rest_get.return_value = {"number": 200, "state": "open"}
        self.github.rest_patch.return_value = {"number": 200, **PAYLOAD}
        self.auth = self.enterContext(patch.object(command, "assert_gh_authenticated"))
        self.enterContext(patch.object(command, "GhCliClient", return_value=self.github))

    @staticmethod
    def run_command(*flags, comment=COMMENT, number="200"):
        output = StringIO()
        with redirect_stdout(output):
            status = command.main(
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
        return status, json.loads(output.getvalue())

    def test_dry_run_reads_exact_alert_without_updating(self):
        status, result = self.run_command("--dry-run")
        require_equal(status, 0)
        self.github.rest_get.assert_called_once_with(ENDPOINT)
        self.github.rest_patch.assert_not_called()
        require_equal(result["Data"]["outcome"], "would_dismiss")

    def test_saves_evidence_then_reports_verified_dismissal(self):
        status, result = self.run_command()
        require_equal(status, 0)
        self.github.rest_patch.assert_called_once_with(ENDPOINT, PAYLOAD)
        require_equal(result["Data"]["outcome"], "dismissed")

    def test_invalid_input_never_contacts_github(self):
        for comment, number in [("\t\n", "200"), ("x" * 281, "200"), (COMMENT, "0")]:
            with self.subTest(comment=comment, number=number):
                status, _ = self.run_command(comment=comment, number=number)
                require_equal(status, 1)
                require_equal(self.github.mock_calls, [])
                self.auth.assert_not_called()

    def test_other_states_do_not_overwrite_the_alert(self):
        for state in ("fixed", "dismissed"):
            with self.subTest(state=state):
                self.github.rest_get.return_value = {
                    "number": 200,
                    "state": state,
                    "dismissed_reason": "won't fix",
                }
                status, _ = self.run_command()
                require_equal(status, 1)
                self.github.rest_patch.assert_not_called()

    def test_retry_with_identical_audit_record_is_a_noop(self):
        self.github.rest_get.return_value = {"number": 200, **PAYLOAD}
        status, result = self.run_command()
        require_equal(status, 0)
        self.github.rest_patch.assert_not_called()
        require_equal(result["Data"]["outcome"], "already_dismissed")

    def test_get_with_different_alert_number_prevents_update(self):
        self.github.rest_get.return_value = {"number": 201, "state": "open"}
        status, _ = self.run_command()
        require_equal(status, 3)
        self.github.rest_patch.assert_not_called()

    def test_patch_must_confirm_the_requested_dismissal(self):
        responses = [
            [],
            {"number": 201, **PAYLOAD},
            {"number": 200.0, **PAYLOAD},
            {"number": 200, "state": "open"},
        ]
        for response in responses:
            with self.subTest(response=response):
                self.github.rest_patch.return_value = response
                status, _ = self.run_command()
                require_equal(status, 3)

    def test_classifies_api_refusal(self):
        cases = [
            (RuntimeError("Forbidden (HTTP 403)"), 4),
            (RuntimeError("Unauthorized (HTTP 401)"), 4),
            (RuntimeError("API rate limit exceeded (HTTP 403)"), 3),
            (command.GhCliTimeoutError("gh", 30), 3),
        ]
        for error, expected in cases:
            with self.subTest(error=error):
                self.github.rest_patch.side_effect = error
                status, _ = self.run_command()
                require_equal(status, expected)
