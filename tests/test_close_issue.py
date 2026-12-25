# taste-lint: ignore file-size -- 1,598 lines before issue 8277; a split is a separate change
"""Tests for close_issue.py skill script (issue #2380)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.containment_fixtures import private_dir

# ---------------------------------------------------------------------------
# Import the script via importlib (not a package)
# ---------------------------------------------------------------------------
_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1] / ".claude" / "skills" / "github" / "scripts" / "issue"
)


def _import_script(name: str):
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS_DIR / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_mod = _import_script("close_issue")
main = _mod.main

build_parser = _mod.build_parser

pytestmark = pytest.mark.usefixtures("stub_git_probes", "tmp_path_is_temp_root")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


def _state_open():
    return _completed(stdout=json.dumps({"state": "OPEN"}), rc=0)


def _state_closed():
    return _completed(stdout=json.dumps({"state": "CLOSED"}), rc=0)


def _comments(*bodies: str):
    return _completed(stdout=json.dumps({"comments": [{"body": b} for b in bodies]}), rc=0)


def _paginated_comments(*pages: list[str]):
    return _completed(
        stdout=json.dumps([[{"body": body} for body in page] for page in pages]),
        rc=0,
    )


def _envelope(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


# ---------------------------------------------------------------------------
# build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_issue_required(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args([])

    def test_default_reason_is_completed(self):
        args = build_parser().parse_args(["--issue", "5"])
        assert args.reason == "completed"

    def test_reason_not_planned_accepted(self):
        args = build_parser().parse_args(["--issue", "5", "--reason", "not planned"])
        assert args.reason == "not planned"

    def test_invalid_reason_rejected(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["--issue", "5", "--reason", "wontfix"])

    def test_comment_and_comment_file_mutually_exclusive(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["--issue", "5", "--comment", "x", "--comment-file", "f.txt"])


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------


class TestMain:
    def test_not_authenticated_exits_4(self):
        with patch(
            "close_issue.assert_gh_authenticated",
            side_effect=SystemExit(4),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "1"])
            assert exc.value.code == 4

    def test_close_success_no_comment(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open(), _completed(stdout="closed", rc=0)],
            ) as mock_run,
        ):
            rc = main(["--issue", "50"])
        assert rc == 0

        env = _envelope(capsys)
        assert env["Success"] is True
        assert env["Error"] is None
        assert env["Metadata"]["Script"] == "close_issue.py"
        data = env["Data"]
        assert data["issue"] == 50
        assert data["state"] == "closed"
        assert data["reason"] == "completed"
        assert data["commented"] is False

        # State check and close call ran (no comment POST).
        assert mock_run.call_count == 2
        close_args = mock_run.call_args_list[1].args[0]
        assert close_args[:3] == ["gh", "issue", "close"]
        assert "--reason" in close_args
        assert close_args[close_args.index("--reason") + 1] == "completed"

    def test_close_with_reason_not_planned(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open(), _completed(rc=0)],
            ) as mock_run,
        ):
            rc = main(["--issue", "7", "--reason", "not planned"])
        assert rc == 0
        data = _envelope(capsys)["Data"]
        assert data["reason"] == "not planned"
        close_args = mock_run.call_args_list[1].args[0]
        assert close_args[close_args.index("--reason") + 1] == "not planned"

    def test_close_with_comment_posts_then_closes(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(stdout="{}", rc=0),
                    _completed(stdout="closed", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "9", "--comment", "Fixed in PR #10"])
        assert rc == 0
        data = _envelope(capsys)["Data"]
        assert data["commented"] is True

        # State check, close, then comment. Closing first avoids duplicate
        # comments if the close operation fails and callers retry.
        assert mock_run.call_count == 3
        close_args = mock_run.call_args_list[1].args[0]
        assert close_args[:3] == ["gh", "issue", "close"]
        post_args = mock_run.call_args_list[2].args[0]
        assert post_args[:2] == ["gh", "api"]
        assert "comments" in post_args[2]
        # The comment body is passed as JSON on stdin.
        post_input = mock_run.call_args_list[2].kwargs["input"]
        assert json.loads(post_input)["body"] == "Fixed in PR #10"

    def test_comment_from_file(self, tmp_path, capsys, monkeypatch):
        comment_path = tmp_path / "body.md"
        comment_path.write_text("Closing per triage.", encoding="utf-8")
        monkeypatch.setenv("GITHUB_WORKSPACE", str(tmp_path))
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(stdout="{}", rc=0),
                    _completed(stdout="closed", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "11", "--comment-file", comment_path.name])
        assert rc == 0
        assert _envelope(capsys)["Data"]["commented"] is True
        post_input = mock_run.call_args_list[2].kwargs["input"]
        assert json.loads(post_input)["body"] == "Closing per triage."

    def test_missing_comment_file_exits_2(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_state_open(),
            ) as mock_run,
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "12", "--comment-file", "missing.md"])
            assert exc.value.code == 2
        mock_run.assert_not_called()
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 2

    def test_comment_file_outside_every_root_exits_2(
        self, external_tmp_path, capsys, monkeypatch, stub_temp_roots
    ):
        work = external_tmp_path / "work"
        work.mkdir()
        outside = external_tmp_path / "outside.md"
        outside.write_text("secret", encoding="utf-8")
        monkeypatch.setenv("GITHUB_WORKSPACE", str(work))
        stub_temp_roots()
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_state_open(),
            ) as mock_run,
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "12", "--comment-file", "../outside.md"])
            assert exc.value.code == 2
        mock_run.assert_not_called()
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Type"] == "InvalidParams"
        assert "Comment file must be under" in env["Error"]["Message"]

    def test_scratchpad_comment_file_under_temp_dir_closes(self, tmp_path, capsys, monkeypatch):
        """Issue #6667: a /tmp/claude-<uid>/ scratchpad file is accepted."""
        workspace = tmp_path / "workspace"
        workspace.mkdir()
        scratch = private_dir(tmp_path / "claude-1000" / "scratchpad")
        comment_path = scratch / "close5369.md"
        comment_path.write_text("Closing from scratchpad.", encoding="utf-8")
        monkeypatch.setenv("GITHUB_WORKSPACE", str(workspace))
        monkeypatch.setenv("TMPDIR", str(tmp_path))
        with (
            patch("close_issue.assert_gh_authenticated"),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(stdout="{}", rc=0),
                    _completed(stdout="closed", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "11", "--comment-file", str(comment_path)])
        assert rc == 0
        assert _envelope(capsys)["Data"]["commented"] is True
        post_input = mock_run.call_args_list[2].kwargs["input"]
        assert json.loads(post_input)["body"] == "Closing from scratchpad."

    def test_symlink_in_temp_dir_pointing_outside_exits_2(
        self, tmp_path, external_tmp_path, capsys, monkeypatch, stub_temp_roots
    ):
        target = external_tmp_path / "secret.md"
        target.write_text("secret", encoding="utf-8")
        link = tmp_path / "link.md"
        try:
            link.symlink_to(target)
        except OSError:
            pytest.skip("symlinks unavailable")
        work = external_tmp_path / "work"
        work.mkdir()
        monkeypatch.setenv("GITHUB_WORKSPACE", str(work))
        stub_temp_roots(tmp_path)
        with (
            patch("close_issue.assert_gh_authenticated"),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("subprocess.run", return_value=_state_open()) as mock_run,
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "12", "--comment-file", str(link)])
            assert exc.value.code == 2
        mock_run.assert_not_called()
        assert _envelope(capsys)["Error"]["Type"] == "InvalidParams"

    def test_workspace_root_is_not_an_approved_root(
        self, external_tmp_path, capsys, monkeypatch, stub_temp_roots
    ):
        work = external_tmp_path / "work"
        work.mkdir()
        (work / "note.md").write_text("workspace file", encoding="utf-8")
        monkeypatch.setenv("GITHUB_WORKSPACE", str(work))
        stub_temp_roots()
        with (
            patch("close_issue.assert_gh_authenticated"),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("subprocess.run", return_value=_state_open()) as mock_run,
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "12", "--comment-file", "note.md"])
            assert exc.value.code == 2
        mock_run.assert_not_called()
        assert _envelope(capsys)["Error"]["Type"] == "InvalidParams"

    def test_comment_base_uses_repo_root_when_workspace_missing(self, tmp_path, monkeypatch):
        nested = tmp_path / "nested"
        nested.mkdir()
        monkeypatch.chdir(nested)
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)

        assert _mod._comment_base_dir() == Path(__file__).resolve().parents[1]

    def test_comment_base_falls_back_to_script_parent(self, external_tmp_path, monkeypatch):
        script_dir = external_tmp_path / "installed" / "scripts"
        script_dir.mkdir(parents=True)
        nested = external_tmp_path / "cwd"
        nested.mkdir()
        monkeypatch.chdir(nested)
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
        monkeypatch.setattr(_mod, "__file__", str(script_dir / "close_issue.py"))

        assert _mod._comment_base_dir() == script_dir.resolve()

    def test_comment_base_ignores_unrelated_parent_claude_dir(self, external_tmp_path, monkeypatch):
        parent = external_tmp_path / "parent"
        script_dir = parent / "installed" / "scripts"
        script_dir.mkdir(parents=True)
        (parent / ".claude").mkdir()
        nested = external_tmp_path / "cwd"
        nested.mkdir()
        monkeypatch.chdir(nested)
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
        monkeypatch.setattr(_mod, "__file__", str(script_dir / "close_issue.py"))

        assert _mod._comment_base_dir() == script_dir.resolve()

    def test_comment_base_expands_workspace(self, tmp_path, monkeypatch):
        workspace = tmp_path / "workspace"
        workspace.mkdir()
        monkeypatch.setenv("GITHUB_WORKSPACE", str(workspace))

        assert _mod._comment_base_dir() == workspace.resolve()

    def test_issue_not_found_exits_3(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stderr="Could not resolve to an Issue", rc=1),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "404"])
            assert exc.value.code == 3
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 3
        assert env["Error"]["Type"] == "NotFound"

    def test_issue_state_auth_failure_exits_4(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stderr="not logged in", rc=1),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "401"])
            assert exc.value.code == 4
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 4
        assert env["Error"]["Type"] == "AuthError"

    def test_issue_state_author_error_is_api_error(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stderr="author is invalid", rc=1),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "401"])
            assert exc.value.code == 3
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 3
        assert env["Error"]["Type"] == "ApiError"

    def test_issue_state_non_dict_json_treated_as_open(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _completed(stdout="null", rc=0),
                    _completed(stdout="closed", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "18"])
        assert rc == 0
        assert mock_run.call_count == 2
        assert _envelope(capsys)["Data"]["action"] == "closed"

    def test_already_closed_with_missing_comment_posts_once(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_closed(),
                    _comments(),
                    _completed(stdout="{}", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "18", "--comment", "Closing note"])
        assert rc == 0
        assert mock_run.call_count == 3
        post_args = mock_run.call_args_list[2].args[0]
        assert post_args[:2] == ["gh", "api"]
        env = _envelope(capsys)
        assert env["Data"]["action"] == "already_closed"
        assert env["Data"]["commented"] is True
        assert env["Data"]["commentAlreadyPresent"] is False

    def test_already_closed_with_existing_comment_skips_duplicate(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_closed(),
                    _comments("Closing note"),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "18", "--comment", "Closing note"])
        assert rc == 0
        assert mock_run.call_count == 2
        env = _envelope(capsys)
        assert env["Data"]["commented"] is False
        assert env["Data"]["commentAlreadyPresent"] is True

    def test_already_closed_dedup_checks_all_comment_pages(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_closed(),
                    _paginated_comments(["older note"], ["Closing note"]),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "18", "--comment", "Closing note"])
        assert rc == 0
        assert mock_run.call_count == 2
        comment_lookup_args = mock_run.call_args_list[1].args[0]
        assert comment_lookup_args[:2] == ["gh", "api"]
        assert "--paginate" in comment_lookup_args
        assert "--slurp" in comment_lookup_args
        env = _envelope(capsys)
        assert env["Data"]["commented"] is False
        assert env["Data"]["commentAlreadyPresent"] is True

    def test_invalid_utf8_comment_file_exits_2(self, tmp_path, capsys, monkeypatch):
        comment_path = tmp_path / "body.md"
        comment_path.write_bytes(b"\xff\xfe")
        monkeypatch.setenv("GITHUB_WORKSPACE", str(tmp_path))
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_state_open(),
            ) as mock_run,
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--issue", "12", "--comment-file", comment_path.name])
            assert exc.value.code == 2
        mock_run.assert_not_called()
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 2
        assert env["Error"]["Type"] == "InvalidParams"

    def test_close_api_failure_exits_3(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open(), _completed(stderr="HTTP 404", rc=1)],
            ),
        ):
            rc = main(["--issue", "13"])
        assert rc == 3
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 3
        assert env["Error"]["Type"] == "ApiError"

    def test_comment_post_failure_exits_3_after_close(self, capsys):
        """A failed comment POST returns code 3 after a successful close."""
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(rc=0),
                    _completed(stderr="HTTP 403", rc=1),
                ],
            ) as mock_run,
        ):
            assert main(["--issue", "14", "--comment", "note"]) == 3
        # State check, close, and comment POST ran.
        assert mock_run.call_count == 3
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 3

    def test_comment_post_auth_failure_exits_4(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(rc=0),
                    _completed(stderr="HTTP 401: requires authentication", rc=1),
                ],
            ),
        ):
            assert main(["--issue", "14", "--comment", "note"]) == 4
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 4
        assert env["Error"]["Type"] == "AuthError"

    def test_whitespace_only_comment_is_not_posted(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open(), _completed(rc=0)],
            ) as mock_run,
        ):
            rc = main(["--issue", "15", "--comment", "   "])
        assert rc == 0
        # No comment POST; only state check and close call.
        assert mock_run.call_count == 2
        assert _envelope(capsys)["Data"]["commented"] is False

    def test_close_auth_failure_returns_4(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(stderr="Bad credentials", rc=1),
                ],
            ),
        ):
            rc = main(["--issue", "17"])
        assert rc == 4
        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 4
        assert env["Error"]["Type"] == "AuthError"

    def test_already_closed_posts_missing_comment_without_close(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_closed(),
                    _comments(),
                    _completed(stdout="{}", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(["--issue", "16", "--comment", "retry note"])
        assert rc == 0
        data = _envelope(capsys)["Data"]
        assert data["state"] == "closed"
        assert data["action"] == "already_closed"
        assert data["commented"] is True
        assert data["commentAlreadyPresent"] is False
        assert mock_run.call_count == 3
        assert mock_run.call_args_list[2].args[0][:2] == ["gh", "api"]


# ---------------------------------------------------------------------------
# extract_claims (pure parser; no I/O)
# ---------------------------------------------------------------------------


class TestExtractClaims:
    """The claim parser pulls SHAs and PR numbers out of a comment body."""

    def test_no_claims_returns_empty(self):
        claims = _mod.extract_claims("Closing as completed. No further action needed.")
        assert claims.commits == ()
        assert claims.prs == ()

    def test_resolved_by_commit_short_sha(self):
        claims = _mod.extract_claims("Resolved by commit 61c56cbe (Feb 19, 2026).")
        assert claims.commits == ("61c56cbe",)

    def test_resolved_by_commit_full_sha(self):
        claims = _mod.extract_claims(
            "Resolved by commit deadbeefcafe1234567890abcdef0123456789ab.",
        )
        assert claims.commits == ("deadbeefcafe1234567890abcdef0123456789ab",)

    def test_resolved_by_pr_number(self):
        claims = _mod.extract_claims("Resolved by PR #1024 which standardized outputs.")
        assert claims.prs == (1024,)

    def test_fixed_in_pr_phrasing(self):
        claims = _mod.extract_claims("Fixed in PR #42.")
        assert claims.prs == (42,)

    def test_closed_via_pr_phrasing(self):
        claims = _mod.extract_claims("Auto-closed via Closes #907 on PR #1024.")
        # "Closes #N" trailer text mentions the issue being closed, not a fix
        # source; only PR #1024 is the claimed resolver.
        assert claims.prs == (1024,)

    def test_extracts_multiple_distinct_shas(self):
        claims = _mod.extract_claims(
            "Resolved by commit abc1234 and follow-up commit def5678.",
        )
        assert claims.commits == ("abc1234", "def5678")

    def test_ignores_short_hex_words(self):
        # 6 chars is below the 7-char short-SHA floor; not a claim.
        claims = _mod.extract_claims("Resolved by commit abc123.")
        assert claims.commits == ()

    def test_ignores_decimal_numbers_outside_pr_context(self):
        claims = _mod.extract_claims("Closed because count was 1024 items.")
        assert claims.prs == ()

    def test_dedups_repeated_claims(self):
        claims = _mod.extract_claims(
            "Resolved by commit abc1234. See commit abc1234 for context.",
        )
        assert claims.commits == ("abc1234",)


# ---------------------------------------------------------------------------
# verify_claims (gh / GraphQL probes)
#
# Three outcomes per claim, not two (issue #4951): verified good, verified
# bad (exit 1), and "the probe never answered" (exit 3 external, 4 auth).
# Commit claims still probe REST directly; PR claims go through the shared
# tri-state reader, so they are mocked at different seams.
# ---------------------------------------------------------------------------


def _commit_found():
    return _completed(stdout='{"sha":"abc1234"}', rc=0)


def _commit_missing():
    return _completed(stderr="Not Found", rc=1)


def _commit_probe_500():
    return _completed(stderr="gh: Internal Server Error (HTTP 500)", rc=1)


def _commit_probe_auth_failure():
    return _completed(stderr="gh: Bad credentials (HTTP 401)", rc=1)


def _pr_state(status, *, number=1024, state=None, detail="", exit_code=0):
    """Build a PrMergeState from the module under test.

    Uses ``_mod.PrMergeState`` rather than importing the class through
    ``scripts.github_core``: the script loads the plugin copy under
    ``.claude/lib``, so the two enum objects are distinct and an ``is``
    comparison across them would silently never match.
    """
    return _mod.PrMergeState(
        owner="o",
        repo="r",
        number=number,
        status=status,
        state=state,
        detail=detail,
        exit_code=exit_code,
    )


def _pr_merged(number=1024):
    return _pr_state(_mod.PrMergeStatus.MERGED, number=number, state="MERGED")


def _pr_open(number=1024):
    return _pr_state(_mod.PrMergeStatus.UNMERGED, number=number, state="OPEN")


def _pr_closed_unmerged(number=1024):
    return _pr_state(_mod.PrMergeStatus.UNMERGED, number=number, state="CLOSED")


def _pr_absent(number=1024):
    return _pr_state(_mod.PrMergeStatus.NOT_FOUND, number=number)


def _pr_probe_failed(number=1024, detail="HTTP 502 Bad Gateway", exit_code=3):
    return _pr_state(
        _mod.PrMergeStatus.PROBE_FAILED,
        number=number,
        detail=detail,
        exit_code=exit_code,
    )


def _patch_pr_reader(*states):
    return patch("close_issue.read_pr_merge_state", side_effect=list(states))


class TestVerifyClaims:
    """The verifier confirms each claim resolves against GitHub before close."""

    def test_no_claims_returns_clean(self):
        result = _mod.verify_claims(
            _mod.Claims(commits=(), prs=()),
            owner="o",
            repo="r",
        )
        assert result.failures == ()
        assert result.probe_errors == ()
        assert result.blocked is False
        assert result.exit_code == 0

    def test_resolvable_commit_passes(self):
        with patch("subprocess.run", side_effect=[_commit_found()]) as mock_run:
            result = _mod.verify_claims(
                _mod.Claims(commits=("abc1234",), prs=()),
                owner="o",
                repo="r",
            )
        assert result.blocked is False
        # Probe used gh api repos/o/r/commits/abc1234.
        probe_args = mock_run.call_args_list[0].args[0]
        assert probe_args[:2] == ["gh", "api"]
        assert probe_args[2] == "repos/o/r/commits/abc1234"

    def test_commit_probe_decodes_utf8_with_replacement(self):
        with patch("subprocess.run", side_effect=[_commit_found()]) as mock_run:
            result = _mod.verify_claims(
                _mod.Claims(commits=("abc1234",), prs=()),
                owner="o",
                repo="r",
            )

        assert result.blocked is False
        for call in mock_run.call_args_list:
            assert call.kwargs["encoding"] == "utf-8"
            assert call.kwargs["errors"] == "replace"
            assert "text" not in call.kwargs

    def test_missing_commit_fails(self):
        with patch("subprocess.run", side_effect=[_commit_missing()]):
            result = _mod.verify_claims(
                _mod.Claims(commits=("61c56cbe",), prs=()),
                owner="o",
                repo="r",
            )
        assert len(result.failures) == 1
        assert "61c56cbe" in result.failures[0]
        assert "commit" in result.failures[0].lower()
        assert result.exit_code == 1

    def test_commit_probe_api_failure_is_not_a_missing_commit(self):
        # A 500 says nothing about whether the commit exists.
        with patch("subprocess.run", side_effect=[_commit_probe_500()]):
            result = _mod.verify_claims(
                _mod.Claims(commits=("61c56cbe",), prs=()),
                owner="o",
                repo="r",
            )
        assert result.failures == ()
        assert len(result.probe_errors) == 1
        assert "could not verify" in result.probe_errors[0]
        assert "does not exist" not in result.probe_errors[0]
        assert result.exit_code == 3

    def test_commit_probe_auth_failure_exits_4(self):
        with patch("subprocess.run", side_effect=[_commit_probe_auth_failure()]):
            result = _mod.verify_claims(
                _mod.Claims(commits=("61c56cbe",), prs=()),
                owner="o",
                repo="r",
            )
        assert result.failures == ()
        assert result.exit_code == 4

    def test_commit_probe_timeout_exits_3_not_1(self):
        # subprocess.TimeoutExpired is not caught by the gh returncode check;
        # uncaught it would end the process with Python's exit 1, which
        # ADR-035 reserves for a verified logic failure.
        with patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["gh", "api"], timeout=30),
        ):
            result = _mod.verify_claims(
                _mod.Claims(commits=("61c56cbe",), prs=()),
                owner="o",
                repo="r",
            )
        assert result.failures == ()
        assert result.exit_code == 3

    def test_commit_probe_silent_failure_is_unverifiable(self):
        # Nonzero exit with no output proves nothing; fail closed as external.
        with patch("subprocess.run", side_effect=[_completed(rc=1)]):
            result = _mod.verify_claims(
                _mod.Claims(commits=("61c56cbe",), prs=()),
                owner="o",
                repo="r",
            )
        assert result.failures == ()
        assert result.exit_code == 3

    def test_merged_pr_passes(self):
        with _patch_pr_reader(_pr_merged()):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1024,)),
                owner="o",
                repo="r",
            )
        assert result.blocked is False
        assert result.exit_code == 0

    def test_pr_probe_reads_the_cited_number(self):
        with patch(
            "close_issue.read_pr_merge_state",
            return_value=_pr_merged(4729),
        ) as mock_reader:
            _mod.verify_claims(
                _mod.Claims(commits=(), prs=(4729,)),
                owner="rjmurillo",
                repo="ai-agents",
            )
        assert mock_reader.call_args.args == ("rjmurillo", "ai-agents", 4729)

    def test_open_pr_fails(self):
        with _patch_pr_reader(_pr_open()):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1024,)),
                owner="o",
                repo="r",
            )
        assert len(result.failures) == 1
        assert "#1024" in result.failures[0]
        assert "merged" in result.failures[0].lower()
        assert result.exit_code == 1

    def test_closed_unmerged_pr_fails(self):
        with _patch_pr_reader(_pr_closed_unmerged()):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1024,)),
                owner="o",
                repo="r",
            )
        assert len(result.failures) == 1
        assert result.exit_code == 1

    def test_absent_pr_fails_as_a_bad_claim(self):
        with _patch_pr_reader(_pr_absent(999999)):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(999999,)),
                owner="o",
                repo="r",
            )
        assert len(result.failures) == 1
        assert "does not exist" in result.failures[0]
        assert result.exit_code == 1

    def test_pr_probe_failure_is_not_reported_as_unmerged(self):
        # The 2026-08-13 incident (issue #4951): PR #4729 merged 2026-08-07 and
        # PR #3076 merged 2026-07-16 were both published as "not merged"
        # because their REST probes failed.
        with _patch_pr_reader(
            _pr_probe_failed(4729),
            _pr_probe_failed(3076),
        ):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(4729, 3076)),
                owner="rjmurillo",
                repo="ai-agents",
            )
        assert result.failures == ()
        assert len(result.probe_errors) == 2
        for message in result.probe_errors:
            assert "not merged" not in message
            assert "could not verify" in message
        assert result.exit_code == 3

    def test_pr_probe_auth_failure_exits_4(self):
        with _patch_pr_reader(
            _pr_probe_failed(detail="Bad credentials", exit_code=4),
        ):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1024,)),
                owner="o",
                repo="r",
            )
        assert result.failures == ()
        assert result.exit_code == 4

    def test_pr_probe_malformed_response_exits_3(self):
        with _patch_pr_reader(
            _pr_probe_failed(detail="GraphQL pullRequest.merged was not a boolean"),
        ):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1024,)),
                owner="o",
                repo="r",
            )
        assert result.failures == ()
        assert result.exit_code == 3
        assert "not a boolean" in result.probe_errors[0]

    def test_multiple_failures_collected(self):
        with (
            patch(
                "subprocess.run",
                side_effect=[_commit_missing()],
            ),
            _patch_pr_reader(_pr_open()),
        ):
            result = _mod.verify_claims(
                _mod.Claims(commits=("61c56cbe",), prs=(1024,)),
                owner="o",
                repo="r",
            )
        assert len(result.failures) == 2

    def test_every_claim_is_probed_even_after_the_first_failure(self):
        with _patch_pr_reader(_pr_open(1), _pr_probe_failed(2), _pr_merged(3)):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1, 2, 3)),
                owner="o",
                repo="r",
            )
        assert len(result.failures) == 1
        assert len(result.probe_errors) == 1

    def test_probe_failure_outranks_verified_failure(self):
        # An incomplete pass cannot be published as a finished judgment, so
        # the retryable code wins; the envelope still carries both lists.
        with _patch_pr_reader(_pr_open(1), _pr_probe_failed(2)):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1, 2)),
                owner="o",
                repo="r",
            )
        assert result.failures
        assert result.probe_errors
        assert result.exit_code == 3

    def test_auth_probe_failure_outranks_external_probe_failure(self):
        with _patch_pr_reader(
            _pr_probe_failed(1, detail="HTTP 502", exit_code=3),
            _pr_probe_failed(2, detail="Bad credentials", exit_code=4),
        ):
            result = _mod.verify_claims(
                _mod.Claims(commits=(), prs=(1, 2)),
                owner="o",
                repo="r",
            )
        assert result.exit_code == 4


# ---------------------------------------------------------------------------
# main with --verify-claims gate (integration; the audit failure mode)
# ---------------------------------------------------------------------------


class TestVerifyClaimsGate:
    """When --verify-claims is set, an unverifiable claim aborts the close."""

    def test_verify_claims_off_skips_verification(self, capsys):
        # The opt-out path keeps backward compatibility: a comment that
        # claims a non-existent commit still closes when --verify-claims is
        # absent. This preserves the legacy contract for callers that have
        # not yet adopted the gate.
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(rc=0),
                    _completed(stdout="{}", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(
                [
                    "--issue",
                    "134",
                    "--comment",
                    "Resolved by commit 61c56cbe (Feb 19, 2026).",
                ],
            )
        assert rc == 0
        # State check + close + comment POST; no verification probes.
        assert mock_run.call_count == 3

    def test_verify_claims_blocks_missing_commit(self, capsys):
        # The exact failure mode from issue #2481 (#134 audit row).
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open(), _commit_missing()],
            ) as mock_run,
        ):
            rc = main(
                [
                    "--issue",
                    "134",
                    "--verify-claims",
                    "--comment",
                    "Resolved by commit 61c56cbe (Feb 19, 2026).",
                ],
            )
        assert rc == 1
        # State check + commit probe; NO close, NO comment POST.
        assert mock_run.call_count == 2
        close_calls = [
            call.args[0]
            for call in mock_run.call_args_list
            if call.args and call.args[0][:3] == ["gh", "issue", "close"]
        ]
        assert close_calls == []

        env = _envelope(capsys)
        assert env["Success"] is False
        assert env["Error"]["Code"] == 1
        assert env["Error"]["Type"] == "VerificationFailed"
        # Failure detail names the unverifiable claim so a human auditor can
        # see exactly which claim broke the gate.
        assert "61c56cbe" in env["Error"]["Message"]

    def test_verify_claims_blocks_unmerged_pr(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open()],
            ) as mock_run,
            _patch_pr_reader(_pr_open()),
        ):
            rc = main(
                [
                    "--issue",
                    "139",
                    "--verify-claims",
                    "--comment",
                    "Resolved by PR #1024.",
                ],
            )
        assert rc == 1
        # State check only; no close, no comment POST.
        assert mock_run.call_count == 1
        env = _envelope(capsys)
        assert env["Error"]["Type"] == "VerificationFailed"
        assert "#1024" in env["Error"]["Message"]
        assert env["Data"]["probeErrors"] == []

    def test_verify_claims_api_failure_exits_3_not_1(self, capsys):
        # Issue #4951: a failed probe used to be published as exit 1 with the
        # sentence "cited PR #N is not merged".
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open()],
            ) as mock_run,
            _patch_pr_reader(_pr_probe_failed(4729)),
        ):
            rc = main(
                [
                    "--issue",
                    "4858",
                    "--verify-claims",
                    "--comment",
                    "Resolved by PR #4729.",
                ],
            )
        assert rc == 3
        # No close was attempted: unverifiable still fails closed.
        assert mock_run.call_count == 1
        env = _envelope(capsys)
        assert env["Error"]["Code"] == 3
        assert env["Error"]["Type"] == "ApiError"
        assert "not merged" not in env["Error"]["Message"]
        assert env["Data"]["failures"] == []
        assert len(env["Data"]["probeErrors"]) == 1

    def test_verify_claims_auth_failure_exits_4(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open()],
            ),
            _patch_pr_reader(
                _pr_probe_failed(1024, detail="Bad credentials", exit_code=4),
            ),
        ):
            rc = main(
                [
                    "--issue",
                    "139",
                    "--verify-claims",
                    "--comment",
                    "Resolved by PR #1024.",
                ],
            )
        assert rc == 4
        env = _envelope(capsys)
        assert env["Error"]["Code"] == 4
        assert env["Error"]["Type"] == "AuthError"
        assert "not merged" not in env["Error"]["Message"]

    def test_verify_claims_malformed_response_exits_3(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open()],
            ),
            _patch_pr_reader(
                _pr_probe_failed(
                    1024,
                    detail="GraphQL pullRequest.merged was not a boolean",
                ),
            ),
        ):
            rc = main(
                [
                    "--issue",
                    "139",
                    "--verify-claims",
                    "--comment",
                    "Resolved by PR #1024.",
                ],
            )
        assert rc == 3
        env = _envelope(capsys)
        assert env["Error"]["Type"] == "ApiError"
        assert "not a boolean" in env["Error"]["Message"]

    def test_verify_claims_passes_when_commit_and_pr_resolve(self, capsys):
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _commit_found(),
                    _completed(rc=0),
                    _completed(stdout="{}", rc=0),
                ],
            ) as mock_run,
            _patch_pr_reader(_pr_merged(999)),
        ):
            rc = main(
                [
                    "--issue",
                    "50",
                    "--verify-claims",
                    "--comment",
                    "Resolved by commit abc1234 (PR #999).",
                ],
            )
        assert rc == 0
        # State + commit probe + close + comment POST (the PR probe is GraphQL).
        assert mock_run.call_count == 4
        data = _envelope(capsys)["Data"]
        assert data["state"] == "closed"
        assert data["commented"] is True

    def test_verify_claims_passes_when_comment_has_no_claims(self, capsys):
        # An "I looked and there are none" comment (e.g. #702 row) needs no
        # commit/PR verification; the gate is for cited artifacts only.
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _state_open(),
                    _completed(rc=0),
                    _completed(stdout="{}", rc=0),
                ],
            ) as mock_run,
        ):
            rc = main(
                [
                    "--issue",
                    "702",
                    "--verify-claims",
                    "--comment",
                    "Closing because the cited gap is no longer reproducible.",
                ],
            )
        assert rc == 0
        # No commit/PR probes since the comment cites neither.
        assert mock_run.call_count == 3

    def test_verify_claims_with_no_comment_skips_gate(self, capsys):
        # No comment = no claim to verify. Backwards compatible with bare
        # gh issue close usage; the gate only applies to comment claims.
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open(), _completed(rc=0)],
            ) as mock_run,
        ):
            rc = main(["--issue", "60", "--verify-claims"])
        assert rc == 0
        assert mock_run.call_count == 2

    def test_verified_failure_keeps_the_documented_headline(self, capsys):
        """Exit 1 keeps the #2481 wording other readers depend on.

        `.serena/memories/github-skill/issue-comment-file-must-live-inside-the-repo.md`
        quotes this sentence as the thing an operator sees, and callers grep
        for it. Issue #4951 changed which situations reach it, not the words.
        """
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open()],
            ),
            _patch_pr_reader(_pr_open()),
        ):
            rc = main(
                [
                    "--issue",
                    "139",
                    "--verify-claims",
                    "--comment",
                    "Resolved by PR #1024.",
                ],
            )
        assert rc == 1
        message = _envelope(capsys)["Error"]["Message"]
        assert message.startswith("Closing comment cites unverifiable artifact(s); aborting close.")

    def test_probe_failure_headline_cannot_be_read_as_a_verdict(self, capsys):
        """Exit 3/4 must not reuse the exit-1 sentence.

        The two outcomes are different facts. Sharing a headline is how the
        #4951 incident read as a verdict on PR #4729 when the probe had
        simply fallen over.
        """
        with (
            patch(
                "close_issue.assert_gh_authenticated",
            ),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[_state_open()],
            ),
            _patch_pr_reader(_pr_probe_failed(4729)),
        ):
            rc = main(
                [
                    "--issue",
                    "4858",
                    "--verify-claims",
                    "--comment",
                    "Resolved by PR #4729.",
                ],
            )
        assert rc == 3
        message = _envelope(capsys)["Error"]["Message"]
        assert message.startswith(
            "Could not verify closing comment claim(s) against GitHub; "
            "aborting close without judging them."
        )
        assert "cites unverifiable artifact" not in message


class TestDryRun:
    @staticmethod
    def _run(argv, responses):
        with (
            patch("close_issue.assert_gh_authenticated"),
            patch(
                "close_issue.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("subprocess.run", side_effect=responses) as mock_run,
        ):
            rc = main(argv)
        return rc, mock_run

    @staticmethod
    def _plan(capsys):
        """Return (action, dryRun, wouldComment, commented) from the envelope."""
        data = _envelope(capsys)["Data"]
        return data["action"], data["dryRun"], data["wouldComment"], data["commented"]

    def test_open_issue_reports_would_close_and_makes_no_write_call(self, capsys):
        rc, mock_run = self._run(
            ["--issue", "50", "--comment", "done", "--dry-run"], [_state_open()]
        )

        assert self._plan(capsys) == ("would_close", True, True, False)
        assert (rc, mock_run.call_count) == (0, 1)

    def test_closed_issue_with_missing_comment_posts_nothing(self, capsys):
        rc, mock_run = self._run(
            ["--issue", "9", "--comment", "new note", "--dry-run"],
            [_state_closed(), _paginated_comments(["unrelated"])],
        )

        assert self._plan(capsys) == ("already_closed", True, True, False)
        assert (rc, mock_run.call_count) == (0, 2)

    def test_closed_issue_with_duplicate_comment_would_not_comment(self, capsys):
        rc, _ = self._run(
            ["--issue", "9", "--comment", "dup", "--dry-run"],
            [_state_closed(), _paginated_comments(["dup"])],
        )

        data = _envelope(capsys)["Data"]
        assert rc == 0
        assert data["wouldComment"] is False

    def test_dry_run_without_comment_never_would_comment(self, capsys):
        rc, _ = self._run(["--issue", "50", "--dry-run"], [_state_open()])

        assert rc == 0
        assert _envelope(capsys)["Data"]["wouldComment"] is False

    def test_default_run_has_no_dry_run_key(self, capsys):
        rc, _ = self._run(["--issue", "50"], [_state_open(), _completed(stdout="ok")])

        assert rc == 0
        assert "dryRun" not in _envelope(capsys)["Data"]

    def test_dry_run_still_propagates_state_lookup_failure(self, capsys):
        with pytest.raises(SystemExit) as exc:
            self._run(
                ["--issue", "50", "--dry-run"],
                [_completed(stderr="Could not resolve to an Issue", rc=1)],
            )

        assert exc.value.code == 3
        assert _envelope(capsys)["Error"]["Type"] == "NotFound"

    def test_dry_run_still_fails_on_a_bad_claim(self, capsys):
        with _patch_pr_reader(_pr_open(1024)):
            rc, mock_run = self._run(
                ["--issue", "50", "--verify-claims", "--comment", "Fixed in PR #1024", "--dry-run"],
                [_state_open()],
            )

        assert rc == 1
        assert mock_run.call_count == 1
        assert "not merged" in _envelope(capsys)["Error"]["Message"]


# The error text names this issue, and it must not read as an auth failure.
_AUTH_NAME = "x/authentication#8"


class FakeGitHub:
    """Holds issues o/r#50, o/r#40, x/y#7 and _AUTH_NAME, and pull request o/r#60.

    The repository o/r was renamed from old/r, and the old name still resolves.

    It answers ``gh`` calls by their arguments, so a test checks the recorded
    state and not a call order.
    """

    def __init__(self, state="OPEN", link="", comments=(), fault="", reason=None):
        self._state = state
        self._reason = reason or ("DUPLICATE" if link else None)
        self._link = link
        self._comments = list(comments)
        self._fault = fault
        self._issue_ids = {"o/r#50": "ID50", "o/r#40": "ID40", "x/y#7": "ID7", _AUTH_NAME: "ID8"}
        if fault == "source is missing":
            del self._issue_ids["o/r#50"]

    def snapshot(self):
        """Return the state, the canonical issue, and the comments of o/r#50."""
        return self._state, self._link, self._comments

    def run(self, argv, **kwargs):
        if argv[1:3] == ["issue", "view"]:
            return self._reply({"state": self._state})
        if argv[1:3] == ["issue", "close"]:
            self._state = "CLOSED"
            return self._reply({})
        if argv[2] == "graphql":
            return self._graphql(dict(arg.split("=", 1) for arg in argv if "=" in arg))
        if "POST" in argv and self._fault == "comment times out":
            raise subprocess.TimeoutExpired(cmd=argv, timeout=30)
        if "POST" in argv and self._fault.startswith("comment: "):
            return _completed(stderr=self._fault, rc=1)
        if "POST" in argv:
            self._comments.append(json.loads(kwargs["input"])["body"])
        elif self._fault == "comment read times out":
            raise subprocess.TimeoutExpired(cmd=argv, timeout=30)
        elif self._fault.startswith("comment read: "):
            return _completed(stderr=self._fault, rc=1)
        return self._reply([[{"body": body} for body in self._comments]])

    @staticmethod
    def _reply(payload):
        return _completed(stdout=json.dumps(payload))

    def _graphql(self, fields):
        step = "close" if "closeIssue" in fields["query"] else "read"
        if self._fault == f"{step} times out":
            raise subprocess.TimeoutExpired(cmd=["gh"], timeout=30)
        if self._fault.startswith(f"{step}: "):
            return _completed(stderr=self._fault, rc=1)
        return self._close(fields) if step == "close" else self._read(fields)

    def _read(self, fields):
        # GitHub ignores case in owner and repository names.
        label = f"{fields['owner']}/{fields['repo']}#{fields['number']}".lower()
        label = label.replace("old/r#", "o/r#")
        node = {"__typename": "Issue", "id": self._issue_ids.get(label), "parent": None}
        pull_request = "o/r#50" if self._fault == "source is a pull request" else "o/r#60"
        if label == pull_request and "issueOrPullRequest" in fields["query"]:
            node = {"__typename": "PullRequest"}
        elif label not in self._issue_ids:
            repository = f"a Repository with the name '{fields['owner']}/{fields['repo']}'."
            missing = repository if label.startswith("no/") else "an Issue"
            return _completed(stderr=f"gh: Could not resolve to {missing}", rc=1)
        repository = {"issueOrPullRequest": {**node, **self._recorded()}}
        if self._fault == "read is empty":
            repository = None
        return self._reply({"data": {"repository": repository}})

    def _close(self, fields):
        by_id = {node_id: label for label, node_id in self._issue_ids.items()}
        if by_id[fields["issue"]] == "o/r#50" and "stateReason: DUPLICATE" in fields["query"]:
            self._state = "OPEN" if self._fault == "issue stays open" else "CLOSED"
            self._reason = "NOT_PLANNED" if self._fault == "reason is dropped" else "DUPLICATE"
            self._link = "" if self._fault == "link is dropped" else by_id[fields["duplicateOf"]]
        return self._reply(
            {"data": {"closeIssue": {"issue": {"state": self._state, **self._recorded()}}}}
        )

    def _recorded(self):
        name, _, number = self._link.partition("#")
        if not name:
            return {"stateReason": self._reason, "duplicateOf": None}
        node_id = self._issue_ids[self._link]
        canonical = {"id": node_id, "number": int(number), "repository": {"nameWithOwner": name}}
        return {"stateReason": self._reason, "duplicateOf": canonical}


class Outcome(NamedTuple):
    """What a run reports, and what GitHub holds after it."""

    code: int
    result: str
    state: str
    link: str
    comments: list[str]


_MARKED = Outcome(0, "closed", "CLOSED", "o/r#40", [])
_REFUSED = Outcome(1, "InvalidParams", "OPEN", "", [])
_API_ERROR = Outcome(3, "ApiError", "OPEN", "", [])
_NOTE = ["--comment", "note"]


class TestDuplicateOf:
    """``--duplicate-of`` (issue #8277), checked on the state GitHub ends up with."""

    @staticmethod
    def _run(github, capsys, *argv):
        with (
            patch("close_issue.assert_gh_authenticated"),
            patch("close_issue.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("subprocess.run", side_effect=github.run),
        ):
            try:
                code = main(["--issue", "50", *argv])
            except SystemExit as exc:
                code = exc.code
        return code, _envelope(capsys)

    @pytest.mark.parametrize(
        ("github", "argv", "expected"),
        [
            pytest.param({}, ["40"], _MARKED, id="open"),
            pytest.param({}, ["#40"], _MARKED, id="hash-number"),
            pytest.param({}, ["O/R#40"], _MARKED, id="other-case"),
            pytest.param({}, ["old/r#40"], _MARKED, id="renamed-repo"),
            pytest.param({}, ["x/y#7"], _MARKED._replace(link="x/y#7"), id="other-repo"),
            pytest.param({}, ["40", *_NOTE], _MARKED._replace(comments=["note"]), id="comment"),
            # Issue #7905 was closed as not planned, with no link recorded.
            pytest.param(
                {"state": "CLOSED"},
                ["40", *_NOTE],
                _MARKED._replace(result="marked_duplicate", comments=["note"]),
                id="closed-without-link",
            ),
            pytest.param(
                {"state": "CLOSED", "comments": ["note"]},
                ["40", *_NOTE],
                _MARKED._replace(result="marked_duplicate", comments=["note"]),
                id="closed-keeps-one-comment",
            ),
            pytest.param(
                {"state": "CLOSED", "link": "x/y#7"},
                ["40"],
                _MARKED._replace(result="marked_duplicate"),
                id="closed-with-other-link",
            ),
            # A write would time out, so this also proves that none is sent.
            pytest.param(
                {"state": "CLOSED", "link": "o/r#40", "fault": "close times out"},
                ["40"],
                _MARKED._replace(result="already_closed"),
                id="closed-with-same-link",
            ),
            # The rerun after a failed comment posts only the comment.
            pytest.param(
                {"state": "CLOSED", "link": "o/r#40", "fault": "close times out"},
                ["40", *_NOTE],
                _MARKED._replace(result="already_closed", comments=["note"]),
                id="closed-with-same-link-posts-missing-comment",
            ),
            pytest.param(
                {},
                ["40", *_NOTE, "--dry-run"],
                Outcome(0, "would_close", "OPEN", "", []),
                id="dry-run-open",
            ),
            pytest.param(
                {"state": "CLOSED"},
                ["40", *_NOTE, "--dry-run"],
                Outcome(0, "would_mark_duplicate", "CLOSED", "", []),
                id="dry-run-closed",
            ),
            pytest.param(
                {"state": "CLOSED", "link": "o/r#40", "reason": "COMPLETED"},
                ["40"],
                _MARKED._replace(result="marked_duplicate"),
                id="closed-with-link-but-other-reason",
            ),
            pytest.param({}, ["50"], _REFUSED, id="itself"),
            pytest.param({}, ["old/r#50"], _REFUSED, id="itself-by-old-name"),
            pytest.param({}, ["60"], _REFUSED, id="pull-request-target"),
            pytest.param({}, ["0"], _REFUSED, id="zero"),
            pytest.param({}, [""], _REFUSED, id="blank"),
            pytest.param({}, ["60", "--dry-run"], _REFUSED, id="dry-run-refuses-too"),
            pytest.param({}, ["999"], _API_ERROR._replace(result="NotFound"), id="missing-target"),
            # GitHub's text quotes this name, which reads like an auth failure.
            pytest.param({}, ["no/authentication#5"], _API_ERROR, id="missing-target-repository"),
            pytest.param(
                {"fault": "source is missing"},
                ["40"],
                _API_ERROR._replace(result="NotFound"),
                id="source-is-missing",
            ),
            pytest.param(
                {"fault": "source is a pull request"},
                ["40", *_NOTE],
                _REFUSED,
                id="source-is-a-pull-request",
            ),
            pytest.param({"fault": "read: HTTP 502"}, ["40"], _API_ERROR, id="read-fails"),
            pytest.param({"fault": "read times out"}, ["40"], _API_ERROR, id="read-times-out"),
            pytest.param({"fault": "read is empty"}, ["40"], _API_ERROR, id="read-is-empty"),
            pytest.param(
                {"fault": "close: rejected"}, ["40", *_NOTE], _API_ERROR, id="close-fails"
            ),
            pytest.param(
                {"fault": "close times out"}, ["40", *_NOTE], _API_ERROR, id="close-times-out"
            ),
            pytest.param(
                {"fault": "close: Bad credentials (HTTP 401)"},
                ["40", *_NOTE],
                _API_ERROR._replace(code=4, result="AuthError"),
                id="close-is-unauthorized",
            ),
            pytest.param(
                {"fault": "link is dropped"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED"),
                id="link-not-recorded",
            ),
            pytest.param(
                {"fault": "reason is dropped"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED", link="o/r#40"),
                id="reason-not-recorded",
            ),
            pytest.param(
                {"fault": "issue stays open"},
                ["40", *_NOTE],
                _API_ERROR._replace(link="o/r#40"),
                id="close-not-recorded",
            ),
            pytest.param(
                {"fault": "comment: rejected"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED", link="o/r#40"),
                id="comment-fails-after-the-mark",
            ),
            pytest.param(
                {"fault": "comment times out"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED", link="o/r#40"),
                id="comment-times-out-after-the-mark",
            ),
            pytest.param(
                {"state": "CLOSED", "link": "o/r#40", "fault": "comment: rejected"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED", link="o/r#40"),
                id="comment-fails-on-an-already-marked-issue",
            ),
            # Without the read, a rerun could post the comment twice.
            pytest.param(
                {"state": "CLOSED", "fault": "comment read: rejected"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED"),
                id="comment-read-fails-before-the-mark",
            ),
            pytest.param(
                {"state": "CLOSED", "fault": "comment read times out"},
                ["40", *_NOTE],
                _API_ERROR._replace(state="CLOSED"),
                id="comment-read-times-out-before-the-mark",
            ),
            pytest.param(
                {"fault": "close: rejected"}, [_AUTH_NAME], _API_ERROR, id="close-fails-auth-name"
            ),
            pytest.param(
                {"fault": "reason is dropped"},
                [_AUTH_NAME],
                _API_ERROR._replace(state="CLOSED", link=_AUTH_NAME),
                id="reason-not-recorded-auth-name",
            ),
            pytest.param(
                {"fault": "comment: rejected"},
                [_AUTH_NAME, *_NOTE],
                _API_ERROR._replace(state="CLOSED", link=_AUTH_NAME),
                id="comment-fails-auth-name",
            ),
        ],
    )
    def test_outcome(self, capsys, github, argv, expected):
        fake = FakeGitHub(**github)
        code, envelope = self._run(fake, capsys, "--duplicate-of", *argv)
        result = envelope["Data"].get("action") or envelope["Error"]["Type"]
        assert Outcome(code, result, *fake.snapshot()) == expected

    def test_envelope_names_the_new_and_the_old_link(self, capsys):
        fake = FakeGitHub(state="CLOSED", link="x/y#7", reason="NOT_PLANNED")
        _, envelope = self._run(fake, capsys, "--duplicate-of", "40")
        assert envelope["Data"] == {
            "issue": 50,
            "owner": "o",
            "repo": "r",
            "state": "closed",
            "reason": "duplicate",
            "duplicateOf": "o/r#40",
            "previousDuplicateOf": "x/y#7",
            "previousReason": "not planned",
            "commented": False,
            "action": "marked_duplicate",
        }

    @pytest.mark.parametrize(
        ("github", "message"),
        [
            # It leaves out the query text that the timeout carries.
            (
                {"fault": "close times out"},
                (
                    "Failed to mark o/r#50 as a duplicate of o/r#40 (previousReason none, "
                    "previousDuplicateOf none): gh timed out after 30s, "
                    "so the result is unknown; it is safe to rerun"
                ),
            ),
            # The link landed, and only this message still knows the old values.
            (
                {"state": "CLOSED", "link": "x/y#7", "fault": "comment: rejected"},
                (
                    "Marked as a duplicate of o/r#40 (previousReason duplicate, "
                    "previousDuplicateOf x/y#7). Failed to post closing comment: comment: rejected"
                ),
            ),
            (
                {"fault": "comment: rejected"},
                (
                    "Marked as a duplicate of o/r#40 (previousReason none, "
                    "previousDuplicateOf none). Failed to post closing comment: comment: rejected"
                ),
            ),
        ],
    )
    def test_error_says_what_failed_and_what_landed(self, capsys, github, message):
        _, envelope = self._run(FakeGitHub(**github), capsys, "--duplicate-of", "40", *_NOTE)
        assert envelope["Error"]["Message"] == message

    @pytest.mark.parametrize("comments", [[], ["note"]])
    def test_dry_run_reports_the_link_and_a_missing_comment(self, capsys, comments):
        fake = FakeGitHub(state="CLOSED", comments=comments)
        _, envelope = self._run(fake, capsys, "--duplicate-of", "40", *_NOTE, "--dry-run")
        reported = {key: envelope["Data"][key] for key in ("duplicateOf", "wouldComment")}
        assert reported == {"duplicateOf": "o/r#40", "wouldComment": not comments}

    def test_pull_request_target_gets_no_linking_advice(self, capsys):
        _, envelope = self._run(FakeGitHub(), capsys, "--duplicate-of", "60")
        message = "o/r#60 is a pull request, and the target must be an issue"
        assert envelope["Error"]["Message"] == message

    def test_bad_claim_blocks_the_close(self, capsys):
        fake = FakeGitHub()
        with _patch_pr_reader(_pr_open(1024)):
            code, _ = self._run(
                fake, capsys, "--duplicate-of", "40", "--verify-claims", "--comment", "PR #1024"
            )
        assert (code, *fake.snapshot()) == (1, "OPEN", "", [])

    def test_plain_close_reports_no_duplicate_fields(self, capsys):
        fake = FakeGitHub()
        _, envelope = self._run(fake, capsys, "--reason", "not planned")
        assert envelope["Data"].keys().isdisjoint({"duplicateOf", "previousDuplicateOf"})


def test_reason_is_refused_with_duplicate_of():
    with pytest.raises(SystemExit, match="2"):
        build_parser().parse_args(
            ["--issue", "5", "--reason", "not planned", "--duplicate-of", "4"]
        )
