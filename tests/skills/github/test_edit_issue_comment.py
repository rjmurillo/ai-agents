"""Tests for edit_issue_comment.py.

Pins the contract that SKILL.md documents:

- Success: the body of one comment is replaced, exit 0, structured output
- Missing comment: exit 3 (real edit and dry run)
- Authorization failure: exit 4 (real edit and dry run)
- Dry run: reads the comment, sends no PATCH
- Invalid parameters: exit 1; blank, escaped-newline, or oversized body, gh
  timeout, gh gone after the auth check: exit 2; gh missing at the auth check:
  exit 4

The real edit runs github_core.update_issue_comment with subprocess.run mocked
to return explicit CompletedProcess objects. No test starts a process.
"""

import json
import subprocess
from unittest.mock import patch

import pytest
from github_core.api import RepoInfo
from github_core.body_file import MAX_BODY_CHARS
from test_helpers import import_skill_script, make_completed_process

mod = import_skill_script("edit_issue_comment")

_NOT_FOUND = "gh: Not Found (HTTP 404)"
_FORBIDDEN = "gh: Resource not accessible by integration (HTTP 403)"
_UPDATED = json.dumps(
    {"id": 77, "html_url": "https://github.com/o/r/issues/1#issuecomment-77", "updated_at": "T"}
)


@pytest.fixture
def boundaries():
    """Patch auth, repo resolution, and the dry-run REST read."""
    with (
        patch.object(mod, "assert_gh_authenticated") as auth,
        patch.object(mod, "resolve_repo_params", return_value=RepoInfo("o", "r")),
        patch.object(mod, "gh_api_get", return_value=({"id": 77}, "")) as read,
    ):
        yield {"auth": auth, "read": read}


def _run(capsys, *argv: str) -> tuple[int, dict]:
    rc = mod.main([*argv, "--output-format", "json"])
    return rc, json.loads(capsys.readouterr().out)["Data"]


class TestEdit:
    def test_replaces_the_body_and_reports_the_result(self, boundaries, capsys):
        with patch("subprocess.run", return_value=make_completed_process(stdout=_UPDATED)) as run:
            rc, data = _run(capsys, "--comment-id", "77", "--body", "Corrected status")
        assert rc == 0
        assert data["status"] == "updated"
        assert data["comment_id"] == 77
        assert data["url"].endswith("#issuecomment-77")
        argv = run.call_args.args[0]
        assert "repos/o/r/issues/comments/77" in argv
        assert "PATCH" in argv
        assert json.loads(run.call_args.kwargs["input"]) == {"body": "Corrected status"}

    def test_body_file_text_is_sent(self, boundaries, capsys):
        with (
            patch.object(mod, "assert_valid_body_file") as check,
            patch.object(mod, "read_body_file_text", return_value="from a file") as read_file,
            patch("subprocess.run", return_value=make_completed_process(stdout=_UPDATED)) as run,
        ):
            rc, _ = _run(capsys, "--comment-id", "77", "--body-file", "body.md")
        assert rc == 0
        check.assert_called_once_with("body.md")
        read_file.assert_called_once_with("body.md", allow_git_dir=True)
        assert json.loads(run.call_args.kwargs["input"]) == {"body": "from a file"}

    def test_multi_line_body_is_sent_unchanged(self, boundaries, capsys):
        body = "line one\n\nline two"
        with patch("subprocess.run", return_value=make_completed_process(stdout=_UPDATED)) as run:
            rc, _ = _run(capsys, "--comment-id", "77", "--body", body)
        assert rc == 0
        assert json.loads(run.call_args.kwargs["input"])["body"] == body

    def test_missing_comment_exits_3(self, boundaries, capsys):
        failed = make_completed_process(returncode=1, stderr=_NOT_FOUND)
        with patch("subprocess.run", return_value=failed), pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 3
        assert "Failed to update comment" in capsys.readouterr().err

    def test_authorization_failure_exits_4(self, boundaries, capsys):
        denied = make_completed_process(returncode=1, stderr=_FORBIDDEN)
        with patch("subprocess.run", return_value=denied), pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 4
        assert "PERMISSION DENIED" in capsys.readouterr().err

    def test_other_api_failure_exits_3(self, boundaries):
        failed = make_completed_process(returncode=1, stderr="gh: Server Error (HTTP 500)")
        with patch("subprocess.run", return_value=failed), pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 3

    def test_unreadable_response_exits_3(self, boundaries):
        with (
            patch("subprocess.run", return_value=make_completed_process(stdout="not json")),
            pytest.raises(SystemExit) as exc,
        ):
            mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 3

    def test_gh_gone_after_auth_check_exits_2(self, boundaries):
        with patch("subprocess.run", side_effect=FileNotFoundError("gh")):
            with pytest.raises(SystemExit) as exc:
                mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 2

    def test_gh_timeout_exits_2(self, boundaries):
        timeout = subprocess.TimeoutExpired(cmd=["gh"], timeout=30)
        with patch("subprocess.run", side_effect=timeout), pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 2

    def test_auth_check_is_rest_only(self, boundaries, capsys):
        with patch("subprocess.run", return_value=make_completed_process(stdout=_UPDATED)):
            _run(capsys, "--comment-id", "77", "--body", "x")
        boundaries["auth"].assert_called_once_with(rest_only=True)

    def test_unauthenticated_session_exits_before_any_edit(self, boundaries):
        boundaries["auth"].side_effect = SystemExit(4)
        with patch("subprocess.run") as run, pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x"])
        assert exc.value.code == 4
        run.assert_not_called()


class TestDryRun:
    def test_dry_run_reads_but_sends_no_patch(self, boundaries, capsys):
        with patch("subprocess.run") as run:
            rc, data = _run(capsys, "--comment-id", "77", "--body", "x", "--dry-run")
        assert rc == 0
        assert data["status"] == "would_update"
        assert data["dryRun"] is True
        boundaries["read"].assert_called_once_with("repos/o/r/issues/comments/77")
        run.assert_not_called()

    def test_dry_run_missing_comment_exits_3(self, boundaries):
        boundaries["read"].return_value = (None, _NOT_FOUND)
        with pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x", "--dry-run"])
        assert exc.value.code == 3

    def test_dry_run_authorization_failure_exits_4(self, boundaries):
        boundaries["read"].return_value = (None, _FORBIDDEN)
        with pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x", "--dry-run"])
        assert exc.value.code == 4

    @pytest.mark.parametrize(
        "text",
        ["gh: Forbidden (HTTP 403)", "gh: API rate limit exceeded (HTTP 403)"],
    )
    def test_dry_run_bare_403_or_rate_limit_read_exits_3(self, boundaries, text):
        boundaries["read"].return_value = (None, text)
        with pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x", "--dry-run"])
        assert exc.value.code == 3

    def test_dry_run_fine_grained_token_refusal_exits_4(self, boundaries):
        boundaries["read"].return_value = (
            None,
            "gh: Resource not accessible by personal access token (HTTP 403)",
        )
        with pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "x", "--dry-run"])
        assert exc.value.code == 4


class TestInvalidParameters:
    @pytest.mark.parametrize(
        "argv",
        [
            ["--comment-id", "77"],
            ["--comment-id", "77", "--body", "x", "--body-file", "b.md"],
            ["--comment-id", "77", "--body", ""],
            ["--comment-id", "77", "--body-file", ""],
            ["--comment-id", "0", "--body", "x"],
            ["--comment-id", "-3", "--body", "x"],
        ],
    )
    def test_invalid_parameters_exit_1(self, boundaries, argv):
        with patch("subprocess.run") as run, pytest.raises(SystemExit) as exc:
            mod.main(argv)
        assert exc.value.code == 1
        run.assert_not_called()

    def test_escaped_newline_body_exits_2(self, boundaries):
        with patch("subprocess.run") as run, pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "line one\\nline two"])
        assert exc.value.code == 2
        run.assert_not_called()

    def test_blank_inline_body_exits_2(self, boundaries):
        with patch("subprocess.run") as run, pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "  \n "])
        assert exc.value.code == 2
        run.assert_not_called()

    def test_blank_body_file_exits_2(self, boundaries):
        with (
            patch.object(mod, "assert_valid_body_file"),
            patch.object(mod, "read_body_file_text", return_value=" \n\t\n"),
            patch("subprocess.run") as run,
            pytest.raises(SystemExit) as exc,
        ):
            mod.main(["--comment-id", "77", "--body-file", "b.md"])
        assert exc.value.code == 2
        run.assert_not_called()

    def test_unreadable_body_file_exits_2(self, boundaries):
        with (
            patch.object(mod, "assert_valid_body_file"),
            patch.object(mod, "read_body_file_text", side_effect=OSError("nope")),
            pytest.raises(SystemExit) as exc,
        ):
            mod.main(["--comment-id", "77", "--body-file", "b.md"])
        assert exc.value.code == 2

    def test_body_at_the_limit_is_sent(self, boundaries, capsys):
        body = "a" * MAX_BODY_CHARS
        with patch("subprocess.run", return_value=make_completed_process(stdout=_UPDATED)) as run:
            rc, _ = _run(capsys, "--comment-id", "77", "--body", body)
        assert rc == 0
        assert json.loads(run.call_args.kwargs["input"])["body"] == body

    @pytest.mark.parametrize("extra", [[], ["--dry-run"]])
    def test_body_over_the_limit_exits_2_before_any_request(self, boundaries, extra):
        with patch("subprocess.run") as run, pytest.raises(SystemExit) as exc:
            mod.main(["--comment-id", "77", "--body", "a" * (MAX_BODY_CHARS + 1), *extra])
        assert exc.value.code == 2
        run.assert_not_called()
        boundaries["read"].assert_not_called()

    def test_missing_comment_id_is_rejected_by_the_parser(self, boundaries):
        with pytest.raises(SystemExit) as exc:
            mod.main(["--body", "x"])
        assert exc.value.code == 2
