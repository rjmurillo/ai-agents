"""Cover the code-scanning dismissal command's mutation boundary."""

import json
from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, call, patch

import dismiss_code_scanning_alert as command
import pytest
from github_core.api import GhAuthResult, GhAuthStatus

ENDPOINT = "repos/example/project/code-scanning/alerts/200"
COMMENT = "The reported value is a list of source paths."
PAYLOAD = {
    "state": "dismissed",
    "dismissed_reason": "false positive",
    "dismissed_comment": COMMENT,
}


def assert_equal(actual, expected):
    if actual != expected:
        pytest.fail(f"Expected {expected!r}, got {actual!r}")


class TestDismissCodeScanningAlert(TestCase):
    def setUp(self):
        self.github = Mock()
        self.github.rest_get.return_value = {"number": 200, "state": "open"}
        self.github.rest_patch.return_value = {"number": 200, **PAYLOAD}
        self.real_auth = command.check_host_auth
        self.real_request = command.request_alert
        self.auth = self.enterContext(
            patch.object(
                command, "check_host_auth", return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED)
            )
        )
        self.request = self.enterContext(
            patch.object(command, "request_alert", side_effect=self.request_mock)
        )

    def request_mock(self, endpoint, payload=None):
        if payload is None:
            return self.github.rest_get(endpoint)
        return self.github.rest_patch(endpoint, payload)

    @staticmethod
    def run_command(*flags, comment=COMMENT, number="200", owner="example", repo="project"):
        output = StringIO()
        with redirect_stdout(output):
            status = command.main(
                [
                    "--owner",
                    owner,
                    "--repo",
                    repo,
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
        assert_equal(status, 0)
        self.github.rest_get.assert_called_once_with(ENDPOINT)
        self.github.rest_patch.assert_not_called()
        assert_equal(result["Data"]["outcome"], "would_dismiss")
        assert_equal(result["Data"]["hostname"], "github.com")

    def test_saves_evidence_then_reports_verified_dismissal(self):
        status, result = self.run_command()
        assert_equal(status, 0)
        self.github.rest_patch.assert_called_once_with(ENDPOINT, PAYLOAD)
        assert_equal(result["Data"]["outcome"], "dismissed")

    def test_get_and_patch_use_the_pinned_hostname(self):
        self.request.side_effect = self.real_request
        get_result = Mock(returncode=0, stdout=json.dumps({"number": 200, "state": "open"}))
        patch_result = Mock(returncode=0, stdout=json.dumps({"number": 200, **PAYLOAD}))
        with patch.object(command, "run_gh", side_effect=[get_result, patch_result]) as run:
            status, _ = self.run_command()
        assert_equal(status, 0)
        target = ["gh", "api", "--hostname", "github.com", ENDPOINT]
        assert_equal(
            run.call_args_list,
            [
                call(target),
                call([*target, "-X", "PATCH", "--input", "-"], input_text=json.dumps(PAYLOAD)),
            ],
        )

    def test_auth_status_and_fallback_use_the_pinned_hostname(self):
        self.auth.side_effect = self.real_auth
        inconclusive = Mock(returncode=1, stdout="", stderr="Temporary service error")
        authenticated = Mock(returncode=0)
        with patch.object(command, "run_gh", side_effect=[inconclusive, authenticated]) as run:
            status, _ = self.run_command("--dry-run")
        assert_equal(status, 0)
        assert_equal(
            run.call_args_list,
            [
                call(["gh", "auth", "status", "--hostname", "github.com"], errors="replace"),
                call(["gh", "api", "user", "--hostname", "github.com"], errors="replace"),
            ],
        )

    def test_invalid_input_never_contacts_github(self):
        for comment, number in [("\t\n", "200"), ("x" * 281, "200"), (COMMENT, "0")]:
            with self.subTest(comment=comment, number=number):
                status, _ = self.run_command(comment=comment, number=number)
                assert_equal(status, 1)
                assert_equal(self.github.mock_calls, [])
                self.auth.assert_not_called()

    def test_empty_repository_names_never_infer_origin(self):
        for target in ({"owner": ""}, {"repo": ""}):
            with self.subTest(target=target):
                status, _ = self.run_command(**target)
                assert_equal(status, 1)
                assert_equal(self.github.mock_calls, [])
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
                assert_equal(status, 1)
                self.github.rest_patch.assert_not_called()

    def test_retry_with_identical_audit_record_is_a_noop(self):
        self.github.rest_get.return_value = {"number": 200, **PAYLOAD}
        status, result = self.run_command()
        assert_equal(status, 0)
        self.github.rest_patch.assert_not_called()
        assert_equal(result["Data"]["outcome"], "already_dismissed")

    def test_get_with_different_alert_number_prevents_update(self):
        self.github.rest_get.return_value = {"number": 201, "state": "open"}
        status, _ = self.run_command()
        assert_equal(status, 3)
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
                assert_equal(status, 3)

    def test_classifies_api_refusal(self):
        cases = [
            (RuntimeError("Forbidden (HTTP 403)"), 4),
            (RuntimeError("Unauthorized (HTTP 401)"), 4),
            (RuntimeError("API rate limit exceeded (HTTP 403)"), 3),
            (TimeoutError("GitHub request timed out"), 3),
        ]
        for error, expected in cases:
            with self.subTest(error=error):
                self.github.rest_patch.side_effect = error
                status, _ = self.run_command()
                assert_equal(status, expected)

    def test_repository_policy_refusal_after_account_auth(self):
        self.auth.side_effect = self.real_auth
        self.request.side_effect = self.real_request
        inconclusive = Mock(returncode=1, stdout="", stderr="Temporary service error")
        authenticated = Mock(returncode=0)
        refused = Mock(
            returncode=1,
            stderr="gh: forbidden (HTTP 403)",
            stdout='{"message": "GitHub access is not enabled for this session."}',
        )
        with patch.object(
            command, "run_gh", side_effect=[inconclusive, authenticated, refused]
        ) as run:
            status, result = self.run_command()
        assert_equal(status, 2)
        assert_equal(result["Error"]["Type"], "ApiError")
        assert_equal(
            run.call_args_list,
            [
                call(["gh", "auth", "status", "--hostname", "github.com"], errors="replace"),
                call(["gh", "api", "user", "--hostname", "github.com"], errors="replace"),
                call(["gh", "api", "--hostname", "github.com", ENDPOINT]),
            ],
        )
