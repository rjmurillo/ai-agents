"""Tests for edit_issue_body.py.

PR #1965 copilot eo6 / epC: skill script lacked coverage. Tests pin:

- Mutual exclusivity of --body / --body-file (exit 1)
- Missing both arguments (exit 1)
- assert_valid_body_file enforcement (exit 2 on bad path)
- gh invocation passes --body-file through (NOT --body) when file given
- gh invocation passes --body when --body provided
- Auth error -> exit 4
- gh CLI missing -> exit 2
- gh timeout -> exit 2
- gh non-zero non-auth -> exit 3
- Success -> exit 0 with structured JSON output
"""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script

mod = import_skill_script(".claude/skills/github/scripts/issue/edit_issue_body.py")
main = mod.main


def _make_proc(
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> MagicMock:
    proc = MagicMock()
    proc.returncode = returncode
    proc.stdout = stdout
    proc.stderr = stderr
    return proc


@pytest.fixture
def mock_auth():
    with patch.object(mod, "resolve_repo_params") as mock_resolve:
        info = MagicMock()
        info.owner = "owner"
        info.repo = "repo"
        mock_resolve.return_value = info
        yield mock_resolve


class TestEditIssueBodyArgs:
    def test_missing_both_body_args_exits_1(self, mock_auth):
        with pytest.raises(SystemExit) as exc:
            main(["--issue", "42"])
        assert exc.value.code == 1

    def test_mutually_exclusive_body_args_exits_1(self, mock_auth, tmp_path):
        with pytest.raises(SystemExit) as exc:
            main(["--issue", "42", "--body", "x", "--body-file", str(tmp_path / "x.md")])
        assert exc.value.code == 1

    def test_empty_body_string_exits_1(self, mock_auth):
        # PR #1965 cursor 6mMA: --body "" must be rejected before the
        # truthiness branch downstream falls through and crashes.
        with pytest.raises(SystemExit) as exc:
            main(["--issue", "42", "--body", ""])
        assert exc.value.code == 1

    def test_empty_body_file_string_exits_1(self, mock_auth):
        # Same shape as test_empty_body_string_exits_1 for --body-file.
        with pytest.raises(SystemExit) as exc:
            main(["--issue", "42", "--body-file", ""])
        assert exc.value.code == 1


class TestEditIssueBodyFileEnforcement:
    def test_invalid_body_file_path_exits_2(self, mock_auth, tmp_path):
        # assert_valid_body_file rejects non-existent / outside-repo paths.
        # Symlinks and traversal are also rejected; testing the
        # not-found path is enough to confirm the gate fires.
        bad = tmp_path / "missing.md"
        with pytest.raises(SystemExit) as exc:
            main(["--issue", "42", "--body-file", str(bad)])
        assert exc.value.code == 2


class TestEditIssueBodySuccess:
    def test_body_inline_calls_gh_with_body(self, mock_auth, capsys):
        captured_args = []

        def fake_run(args, **kwargs):
            captured_args.extend(args)
            return _make_proc(stdout="", stderr="", returncode=0)

        with patch("subprocess.run", side_effect=fake_run):
            result = main(["--issue", "42", "--body", "hello"])
        assert result == 0
        # gh is invoked with --body, NOT --body-file
        assert "--body" in captured_args
        assert captured_args[captured_args.index("--body") + 1] == "hello"
        assert "--body-file" not in captured_args
        data = json.loads(capsys.readouterr().out)
        assert data["Success"] is True
        assert data["Data"]["status"] == "updated"
        assert data["Data"]["issue"] == 42

    def test_body_file_passes_through(
        self, mock_auth, stub_git_probes, tmp_path_is_temp_root, capsys
    ):
        tmp_path = tmp_path_is_temp_root
        # Coderabbit eoz/epC: the body must not become a process arg. Since
        # issue #6919 the strict reader checks the file and gh gets the text
        # on stdin through --body-file -, so gh never reopens the path.
        body_file = tmp_path / "body.md"
        body_file.write_text("file body\n", encoding="utf-8")
        body_file.chmod(0o600)
        captured_args = []
        captured_input = []

        def fake_run(args, **kwargs):
            captured_args.extend(args)
            captured_input.append(kwargs.get("input"))
            return _make_proc(returncode=0)

        with (
            patch("subprocess.run", side_effect=fake_run),
            patch.object(mod, "assert_valid_body_file"),
        ):
            result = main(["--issue", "42", "--body-file", str(body_file)])
        assert result == 0
        assert "--body-file" in captured_args
        idx = captured_args.index("--body-file")
        assert captured_args[idx + 1] == "-"
        assert captured_input == ["file body\n"]
        assert str(body_file) not in captured_args
        # Bare --body should NOT appear with file content as the next arg
        assert "--body" not in captured_args


class TestEditIssueBodyErrors:
    def test_issue_not_found_exits_3(self, mock_auth, capsys):
        # A missing remote issue is an external error (ADR-035), not config.
        proc = _make_proc(returncode=1, stderr="GraphQL: Could not resolve to an Issue (HTTP 404)")
        with patch("subprocess.run", return_value=proc):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "4242", "--body", "x"])
        assert exc.value.code == 3
        assert "HTTP 404" in capsys.readouterr().err

    def test_gh_missing_exits_2(self, mock_auth):
        with patch("subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "x"])
        assert exc.value.code == 2

    def test_gh_timeout_exits_2(self, mock_auth):
        with patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="gh", timeout=30),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "x"])
        assert exc.value.code == 2

    def test_auth_error_exits_4(self, mock_auth):
        proc = _make_proc(returncode=1, stderr="authentication required")
        with patch("subprocess.run", return_value=proc):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "x"])
        assert exc.value.code == 4

    def test_not_logged_in_exits_4(self, mock_auth):
        proc = _make_proc(returncode=1, stderr="error: not logged in")
        with patch("subprocess.run", return_value=proc):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "x"])
        assert exc.value.code == 4

    def test_other_gh_failure_exits_3(self, mock_auth):
        proc = _make_proc(returncode=1, stderr="API rate limit exceeded")
        with patch("subprocess.run", return_value=proc):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "x"])
        assert exc.value.code == 3


class TestEditIssueBodyDryRun:
    def test_dry_run_reports_plan_after_reading_the_issue_and_makes_no_edit(
        self, mock_auth, capsys
    ):
        with patch.object(mod.subprocess, "run", return_value=_make_proc()) as run:
            rc = main(["--issue", "42", "--body", "new text", "--dry-run"])

        data = json.loads(capsys.readouterr().out)["Data"]
        assert rc == 0
        assert data["dryRun"] is True
        assert data["status"] == "would_update"
        assert run.call_count == 1
        assert run.call_args.args[0][:3] == ["gh", "issue", "view"]

    def test_dry_run_on_a_missing_issue_exits_3_like_a_real_edit(self, mock_auth, capsys):
        missing = _make_proc(returncode=1, stderr="Could not resolve to an Issue")
        with patch.object(mod.subprocess, "run", return_value=missing):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "4242", "--body", "new text", "--dry-run"])

        assert exc.value.code == 3
        assert "Failed to read issue #4242 in owner/repo" in capsys.readouterr().err

    def test_dry_run_auth_failure_exits_4(self, mock_auth, capsys):
        denied = _make_proc(returncode=1, stderr="authentication required")
        with patch.object(mod.subprocess, "run", return_value=denied):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "new text", "--dry-run"])

        assert exc.value.code == 4

    def test_dry_run_still_rejects_missing_body(self, mock_auth):
        with patch.object(mod.subprocess, "run") as run:
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--dry-run"])

        assert exc.value.code == 1
        run.assert_not_called()

    def test_dry_run_still_rejects_escaped_newline_body(self, mock_auth):
        with patch.object(mod.subprocess, "run") as run:
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "42", "--body", "a\\nb\\nc\\nd", "--dry-run"])

        assert exc.value.code == 2
        run.assert_not_called()

    def test_default_run_has_no_dry_run_key(self, mock_auth, capsys):
        with patch.object(mod.subprocess, "run", return_value=_make_proc()):
            rc = main(["--issue", "42", "--body", "new text"])

        assert rc == 0
        assert "dryRun" not in json.loads(capsys.readouterr().out)["Data"]
