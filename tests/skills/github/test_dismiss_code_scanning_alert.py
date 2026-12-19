"""Exercise the dismissal CLI against GitHub's single-alert REST contract."""

import json
import runpy
import shutil
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from test_bootstrap_fallback import run_bootstrap_script
from test_helpers import make_completed_process

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "src/claude/skills/github/scripts/dismiss_code_scanning_alert.py"
ENDPOINT = "repos/example/widget/code-scanning/alerts/614"
RULE = "py/clear-text-logging-sensitive-data"
REASON = "The value is a public build ID."
OPEN_ALERT = {"number": 614, "rule": {"id": RULE}, "state": "open"}
DISMISSAL = {
    "state": "dismissed",
    "dismissed_reason": "false positive",
    "dismissed_comment": REASON,
}


def check_equal(actual, expected):
    if actual != expected:
        pytest.fail(f"Expected {expected!r}, got {actual!r}")


def arguments(*extras, alert="614", message=REASON):
    return ("--alert", alert, "--rule-id", RULE, "--message", message, *extras)


class DismissalCli:
    def run_cli(
        self,
        *flags,
        alert=OPEN_ALERT,
        get_error="",
        patch_error="",
        patch_response=OPEN_ALERT | DISMISSAL,
        patch_launch_error=None,
    ):
        self.calls = []

        def fake_gh(command, **kwargs):
            check_equal(command[:2], ["gh", "api"])
            check_equal(command.count(ENDPOINT), 1)
            check_equal(bool(kwargs.get("shell")), expected=False)
            if "--input" in command:
                check_equal(command.count("PATCH"), 1)
                check_equal(command.count(REASON), 0)
                check_equal(json.loads(kwargs["input"]), DISMISSAL)
                self.calls.append("PATCH")
                if patch_launch_error is not None:
                    raise patch_launch_error
                payload, error = patch_response, patch_error
            else:
                check_equal(command.count("PATCH"), 0)
                self.calls.append("GET")
                payload, error = alert, get_error
            stdout = payload if isinstance(payload, str) else json.dumps(payload)
            return make_completed_process(stdout, error, int(bool(error)))

        argv = [
            str(SCRIPT),
            "--owner",
            "example",
            "--repo",
            "widget",
            "--output-format",
            "json",
            *flags,
        ]
        stdout = StringIO()
        with (
            patch("subprocess.run", side_effect=fake_gh),
            patch.object(sys, "argv", argv),
            redirect_stdout(stdout),
            redirect_stderr(StringIO()),
            pytest.raises(SystemExit) as result,
        ):
            runpy.run_path(str(SCRIPT), run_name="__main__")
        self.output = stdout.getvalue()
        return result.value.code


class TestDismissCodeScanningAlert(DismissalCli):
    def test_preview_reads_the_named_alert_without_writing(self):
        check_equal(self.run_cli(*arguments()), 0)
        check_equal(self.calls, ["GET"])
        check_equal(json.loads(self.output)["Data"]["status"], "dry_run")

    def test_apply_writes_only_the_named_alert_and_confirms_state(self):
        check_equal(self.run_cli(*arguments("--apply")), 0)
        check_equal(self.calls, ["GET", "PATCH"])
        check_equal(json.loads(self.output)["Data"]["status"], "dismissed")

    def test_same_dismissal_is_idempotent(self):
        check_equal(self.run_cli(*arguments("--apply"), alert=OPEN_ALERT | DISMISSAL), 0)
        check_equal(self.calls, ["GET"])
        check_equal(json.loads(self.output)["Data"]["status"], "already_dismissed")

    def test_wrong_rule_refuses_write(self):
        alert = OPEN_ALERT | {"rule": {"id": "py/other"}}
        check_equal(self.run_cli(*arguments("--apply"), alert=alert), 1)
        check_equal(self.calls, ["GET"])

    def test_fixed_alert_refuses_write(self):
        alert = OPEN_ALERT | {"state": "fixed"}
        check_equal(self.run_cli(*arguments("--apply"), alert=alert), 1)
        check_equal(self.calls, ["GET"])

    def test_another_dismissal_refuses_write(self):
        alert = OPEN_ALERT | DISMISSAL | {"dismissed_comment": "Another review."}
        check_equal(self.run_cli(*arguments("--apply"), alert=alert), 1)
        check_equal(self.calls, ["GET"])

    def test_nonpositive_number_never_calls_github(self):
        check_equal(self.run_cli(*arguments("--apply", alert="0")), 2)
        check_equal(self.calls, [])

    def test_blank_message_never_calls_github(self):
        check_equal(self.run_cli(*arguments("--apply", message=" ")), 2)
        check_equal(self.calls, [])

    def test_oversized_message_never_calls_github(self):
        check_equal(self.run_cli(*arguments("--apply", message="x" * 281)), 2)
        check_equal(self.calls, [])

    def test_get_refusal_never_reaches_patch(self):
        code = self.run_cli(
            *arguments("--apply"), get_error="gh: Resource not accessible by integration (HTTP 403)"
        )
        check_equal(code, 4)
        check_equal(self.calls, ["GET"])
        check_equal(json.loads(self.output)["Success"], expected=False)

    def test_patch_refusal_is_not_success(self):
        code = self.run_cli(*arguments("--apply"), patch_error="gh: error (HTTP 503)")
        check_equal(code, 3)
        check_equal(self.calls, ["GET", "PATCH"])
        check_equal(json.loads(self.output)["Success"], expected=False)

    def test_unconfirmed_patch_is_not_success(self):
        check_equal(self.run_cli(*arguments("--apply"), patch_response=OPEN_ALERT), 3)
        check_equal(self.calls, ["GET", "PATCH"])
        check_equal(json.loads(self.output)["Error"]["Type"], "VerificationFailed")


class TestDismissalErrors(DismissalCli):
    def test_signed_out_requires_authentication(self):
        error = (
            "To get started with GitHub CLI, please run: gh auth login\n"
            "Alternatively, populate the GH_TOKEN environment variable with a GitHub API "
            "authentication token."
        )
        check_equal(self.run_cli(*arguments("--apply"), get_error=error), 4)
        check_equal(self.calls, ["GET"])
        check_equal(json.loads(self.output)["Error"]["Type"], "AuthError")

    @pytest.mark.parametrize("context", ["in a GitHub Actions workflow", "in automation"])
    def test_signed_out_ci_requires_authentication(self, context):
        error = f"gh: To use GitHub CLI {context}, set the GH_TOKEN environment variable."
        check_equal(self.run_cli(*arguments("--apply"), get_error=error), 4)
        check_equal(self.calls, ["GET"])
        check_equal(json.loads(self.output)["Error"]["Type"], "AuthError")

    def test_archived_repository_is_an_api_failure(self):
        error = "gh: Repository is archived (HTTP 403)"
        check_equal(self.run_cli(*arguments("--apply"), patch_error=error), 3)
        check_equal(self.calls, ["GET", "PATCH"])
        check_equal(json.loads(self.output)["Error"]["Type"], "ApiError")

    def test_personal_access_token_permission_refusal(self):
        error = "gh: Resource not accessible by personal access token (HTTP 403)"
        check_equal(self.run_cli(*arguments("--apply"), patch_error=error), 4)
        check_equal(self.calls, ["GET", "PATCH"])
        check_equal(json.loads(self.output)["Error"]["Type"], "AuthError")

    def test_invalid_patch_json_requires_a_fresh_preview(self):
        check_equal(self.run_cli(*arguments("--apply"), patch_response="bad JSON"), 3)
        error = json.loads(self.output)["Error"]
        check_equal(error["Type"], "VerificationFailed")
        check_equal("Read the alert before retrying." in error["Message"], expected=True)

    def test_patch_launch_failure_identifies_the_unsent_request(self):
        check_equal(self.run_cli(*arguments("--apply"), patch_launch_error=FileNotFoundError()), 3)
        error = json.loads(self.output)["Error"]
        check_equal(error["Type"], "ApiError")
        check_equal(
            error["Message"], "Could not start GitHub CLI for update of example/widget alert 614"
        )

    def test_patch_timeout_says_to_read_before_retry(self):
        check_equal(self.run_cli(*arguments("--apply"), patch_launch_error=TimeoutError()), 3)
        error = json.loads(self.output)["Error"]
        check_equal(error["Type"], "Timeout")
        check_equal("Read the alert before retrying." in error["Message"], expected=True)


def test_help_resolves_the_checkout_skill_alias():
    skill = ROOT / ".agents/skills/github"
    if not skill.is_symlink():
        pytest.skip("The checkout does not materialize skill symlinks")
    script = skill / "scripts/dismiss_code_scanning_alert.py"
    result = run_bootstrap_script(script, {}, ["--help"], interpreter_flags=("-I",))
    check_equal((result.returncode, result.stderr), (0, ""))
    check_equal("--apply" in result.stdout, expected=True)


@pytest.mark.parametrize(
    "roots",
    [
        {"CLAUDE_PLUGIN_ROOT": "src/claude"},
        {"COPILOT_PLUGIN_ROOT": "src/copilot-cli"},
        {"COPILOT_PLUGIN_ROOT": "src/copilot-cli", "CLAUDE_PLUGIN_ROOT": "missing-plugin"},
    ],
)
def test_copied_script_uses_configured_plugin_root(tmp_path, roots):
    detached = tmp_path / SCRIPT.name
    shutil.copyfile(SCRIPT, detached)
    (tmp_path / "skill_bootstrap.py").touch()
    environment = {variable: str(ROOT / root) for variable, root in roots.items()}
    result = run_bootstrap_script(detached, environment, ["--help"], interpreter_flags=("-I",))
    check_equal((result.returncode, result.stderr), (0, ""))
    check_equal("--apply" in result.stdout, expected=True)


def test_detached_script_refuses_unconfigured_adjacent_helper(tmp_path):
    detached = tmp_path / SCRIPT.name
    shutil.copyfile(SCRIPT, detached)
    (tmp_path / "skill_bootstrap.py").touch()
    result = run_bootstrap_script(detached, {}, ["--help"], interpreter_flags=("-I",))
    check_equal(result.returncode, 2)
    check_equal("GitHub skill plugin library not found" in result.stderr, expected=True)


def test_installed_script_falls_back_from_incomplete_configured_root(tmp_path):
    partial_library = tmp_path / "lib" / "github_core"
    partial_library.mkdir(parents=True)
    (partial_library / "__init__.py").touch()
    result = run_bootstrap_script(
        SCRIPT,
        {"CLAUDE_PLUGIN_ROOT": str(tmp_path)},
        ["--help"],
        interpreter_flags=("-I",),
    )
    check_equal((result.returncode, result.stderr), (0, ""))
    check_equal("--apply" in result.stdout, expected=True)
