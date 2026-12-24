"""Tests for get_pull_requests.py skill script."""

from __future__ import annotations

import json
import subprocess
import sys
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(".claude/skills/github/scripts/pr/get_pull_requests.py")
main = _mod.main
build_parser = _mod.build_parser

# The script loads github_core from the plugin lib path, so its GhAuthStatus is
# a different module object from scripts.github_core.api's. Enum identity is
# per-module, so a fixture built from the wrong copy silently misclassifies.
# Take both from the copy the script actually imported.
_lib_api = sys.modules["github_core.api"]
GhAuthResult = _lib_api.GhAuthResult
GhAuthStatus = _lib_api.GhAuthStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


def _prs_json(prs=None):
    if prs is None:
        prs = []
    return json.dumps(prs)


def _pr(number=1, title="PR", head="feature", base="main", state="OPEN"):
    return {
        "number": number,
        "title": title,
        "headRefName": head,
        "baseRefName": base,
        "state": state,
    }


def _parse_envelope(captured_out: str) -> dict:
    """Parse the JSON envelope from captured stdout."""
    # write_skill_output may print an empty-line tail; take the last JSON line.
    line = captured_out.strip().splitlines()[-1]
    return json.loads(line)


def _assert_envelope_shape(envelope: dict, *, success: bool) -> None:
    """Assert the ADR-056 envelope shape."""
    assert set(envelope.keys()) == {"Success", "Data", "Error", "Metadata"}, (
        f"envelope keys mismatch: {sorted(envelope.keys())}"
    )
    assert envelope["Success"] is success
    assert isinstance(envelope["Metadata"], dict)
    assert envelope["Metadata"].get("Script") == "get_pull_requests.py"
    assert "Version" in envelope["Metadata"]
    assert "Timestamp" in envelope["Metadata"]


# ---------------------------------------------------------------------------
# Tests: build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_defaults(self):
        args = build_parser().parse_args([])
        assert args.state == "open"
        assert args.limit == 30
        # ADR-056: every skill script exposes --output-format
        assert args.output_format == "auto"

    def test_all_filters(self):
        args = build_parser().parse_args(
            [
                "--state",
                "merged",
                "--label",
                "bug,P1",
                "--author",
                "alice",
                "--base",
                "main",
                "--head",
                "feature",
                "--limit",
                "100",
            ]
        )
        assert args.state == "merged"
        assert args.label == "bug,P1"
        assert args.author == "alice"
        assert args.limit == 100

    def test_output_format_json(self):
        args = build_parser().parse_args(["--output-format", "json"])
        assert args.output_format == "json"

    def test_search_help_states_open_and_all_let_the_query_decide(self):
        # gh 2.102.0: --state closed or merged ANDs with an is: qualifier
        # (closed plus is:open returns nothing). --state open (the default)
        # does not combine: is:closed in the query returns closed rows.
        help_text = " ".join(build_parser().format_help().split())
        assert "--state closed or merged combines with an is: qualifier" in help_text
        assert (
            "--state open (the default) and all let the query's is: qualifier decide" in help_text
        )

    def test_search_help_does_not_promise_state_always_combines(self):
        help_text = " ".join(build_parser().format_help().split())
        assert "still applies" not in help_text
        assert "use --state all" not in help_text


# ---------------------------------------------------------------------------
# Tests: main
# ---------------------------------------------------------------------------


class TestMain:
    def test_not_authenticated_returns_envelope_with_auth_error(self, capsys):
        with patch(
            "get_pull_requests.check_gh_auth",
            return_value=GhAuthResult(GhAuthStatus.INVALID_CREDENTIALS),
        ):
            rc = main(["--output-format", "json"])
        assert rc == 4
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=False)
        assert envelope["Error"]["Code"] == 4
        assert envelope["Error"]["Type"] == "AuthError"
        assert "gh auth login" in envelope["Error"]["Message"]

    def test_quota_refusal_is_external_not_auth(self, capsys):
        """A quota window must not answer with "run gh auth login" (issue #4344).

        This script gated on the boolean wrapper, which collapses RATE_LIMITED
        to False, so during the #4344 window every pr-autofix gate reported an
        AuthError with exit 4 while the token was valid.
        """
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(
                    GhAuthStatus.RATE_LIMITED,
                    "gh: API rate limit exceeded for user ID 6811113 (HTTP 403)",
                ),
            ),
            patch("subprocess.run", return_value=_completed(stdout="{}", rc=0)),
        ):
            rc = main(["--output-format", "json"])

        assert rc == 3
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=False)
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "ApiError"
        assert "gh auth login" not in envelope["Error"]["Message"]
        assert "rate limit" in envelope["Error"]["Message"].lower()

    def test_transport_failure_is_external_not_auth(self, capsys):
        with patch(
            "get_pull_requests.check_gh_auth",
            return_value=GhAuthResult(
                GhAuthStatus.TRANSIENT_ERROR, "error connecting to api.github.com"
            ),
        ):
            rc = main(["--output-format", "json"])

        assert rc == 3
        envelope = _parse_envelope(capsys.readouterr().out)
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "ApiError"
        assert "gh auth login" not in envelope["Error"]["Message"]

    def test_success_open_prs(self, capsys):
        prs = [_pr(1, "First"), _pr(2, "Second")]
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=_prs_json(prs), rc=0),
            ),
        ):
            rc = main(["--output-format", "json"])
        assert rc == 0
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=True)
        assert envelope["Error"] is None
        pull_requests = envelope["Data"]["PullRequests"]
        assert len(pull_requests) == 2
        assert pull_requests[0]["number"] == 1
        # Schema preserved inside envelope
        assert set(pull_requests[0].keys()) == {"number", "title", "head", "base", "state"}

    def _run_cmd(self, argv):
        """Run main with argv and return (rc, gh argv list)."""
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ) as mock_run,
        ):
            rc = main([*argv, "--output-format", "json"])
        return rc, mock_run.call_args[0][0]

    def test_merged_passes_native_merged_state(self, capsys):
        # gh supports --state merged; the old closed-plus-filter path is gone.
        prs = [_pr(1, "Merged", state="MERGED")]
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=_prs_json(prs), rc=0),
            ) as mock_run,
        ):
            rc = main(["--state", "merged", "--output-format", "json"])
        assert rc == 0
        cmd = mock_run.call_args[0][0]
        assert cmd[cmd.index("--state") + 1] == "merged"
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=True)
        pull_requests = envelope["Data"]["PullRequests"]
        assert len(pull_requests) == 1
        assert pull_requests[0]["state"] == "MERGED"

    def test_state_all_forwards_state_flag(self):
        # Issue #6670: omitting --state makes gh default to open-only.
        rc, cmd = self._run_cmd(["--state", "all"])
        assert rc == 0
        assert cmd[cmd.index("--state") + 1] == "all"

    def test_default_state_forwards_open(self):
        rc, cmd = self._run_cmd([])
        assert rc == 0
        assert cmd[cmd.index("--state") + 1] == "open"

    def test_closed_state_forwarded(self):
        _, cmd = self._run_cmd(["--state", "closed"])
        assert cmd[cmd.index("--state") + 1] == "closed"

    def test_state_all_with_head_forwards_both(self):
        # Repro from issue #6670: merged branch lookup with --state all.
        _, cmd = self._run_cmd(["--head", "fix/x", "--state", "all"])
        assert cmd[cmd.index("--state") + 1] == "all"
        assert cmd[cmd.index("--head") + 1] == "fix/x"

    def test_state_all_with_search_forwards_state(self):
        _, cmd = self._run_cmd(["--search", "4793", "--state", "all"])
        assert cmd[cmd.index("--state") + 1] == "all"
        assert cmd[cmd.index("--search") + 1] == "4793"

    def test_state_merged_with_search_forwards_state(self):
        _, cmd = self._run_cmd(["--search", "4793", "--state", "merged"])
        assert cmd[cmd.index("--state") + 1] == "merged"
        assert cmd[cmd.index("--search") + 1] == "4793"

    def test_state_flag_appears_once(self):
        _, cmd = self._run_cmd(["--search", "x", "--state", "all"])
        assert cmd.count("--state") == 1

    def test_api_error_returns_envelope_with_error(self, capsys):
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="API error"),
            ),
        ):
            rc = main(["--output-format", "json"])
        assert rc == 3
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=False)
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "ApiError"
        assert "API error" in envelope["Error"]["Message"]

    def test_empty_results(self, capsys):
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ),
        ):
            rc = main(["--output-format", "json"])
        assert rc == 0
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=True)
        assert envelope["Data"]["PullRequests"] == []

    def test_search_filter(self, capsys):
        prs = [_pr(5, "Fix auth bug")]
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=_prs_json(prs), rc=0),
            ) as mock_run,
        ):
            rc = main(["--search", "fix auth", "--output-format", "json"])
        assert rc == 0
        cmd = mock_run.call_args[0][0]
        assert "--search" in cmd
        assert "fix auth" in cmd
        # --state is forwarded under --search (issue #6670); other filters are not.
        assert cmd[cmd.index("--state") + 1] == "open"
        assert "--label" not in cmd
        assert "--author" not in cmd
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=True)
        assert len(envelope["Data"]["PullRequests"]) == 1

    def test_invalid_limit_returns_envelope_with_error(self, capsys):
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--limit", "0", "--output-format", "json"])
        assert rc == 2
        envelope = _parse_envelope(capsys.readouterr().out)
        _assert_envelope_shape(envelope, success=False)
        assert envelope["Error"]["Code"] == 2
        assert envelope["Error"]["Type"] == "InvalidParams"
        assert "Limit must be between 1 and 1000" in envelope["Error"]["Message"]

    # Regression: issue #2312. Stdout was a bare JSON list, not the
    # documented ADR-056 envelope. Lock in the envelope shape.
    def test_issue_2312_output_is_envelope_not_bare_list(self, capsys):
        prs = [_pr(2305, "PR A"), _pr(2274, "PR B")]
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=_prs_json(prs), rc=0),
            ),
        ):
            rc = main(["--state", "open", "--limit", "5", "--output-format", "json"])
        assert rc == 0
        parsed = _parse_envelope(capsys.readouterr().out)
        # The regression was: parsed used to be a list. Assert it is now a dict
        # with the documented envelope keys.
        assert isinstance(parsed, dict), (
            "issue #2312 regression: stdout must be the ADR-056 envelope, not a bare list"
        )
        _assert_envelope_shape(parsed, success=True)
        assert "PullRequests" in parsed["Data"]


# ---------------------------------------------------------------------------
# --current-branch
# ---------------------------------------------------------------------------


def _run_current_branch(argv, completed):
    """Run main with --current-branch and return (rc, subprocess.run mock)."""
    with (
        patch(
            "get_pull_requests.check_gh_auth",
            return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
        ),
        patch("subprocess.run", return_value=completed) as mock_run,
    ):
        rc = main(["--current-branch", *argv, "--output-format", "json"])
    return rc, mock_run


class TestCurrentBranch:
    def test_returns_the_branch_pr_and_lets_gh_resolve_it(self, capsys):
        completed = _completed(stdout=json.dumps(_pr(7, base="release")))
        rc, mock_run = _run_current_branch([], completed)
        assert rc == 0
        rows = _parse_envelope(capsys.readouterr().out)["Data"]["PullRequests"]
        assert [(row["number"], row["base"]) for row in rows] == [(7, "release")]
        # A --repo or a branch argument turns off gh's own lookup of the branch's
        # PR, which is what finds a PR whose head is a fork.
        command = mock_run.call_args[0][0]
        assert command[:3] == ["gh", "pr", "view"]
        assert command[3] == "--json" and len(command) == 5

    def test_no_pr_is_an_empty_list(self, capsys):
        completed = _completed(rc=1, stderr='no pull requests found for branch "feature"\n')
        rc, _ = _run_current_branch([], completed)
        assert rc == 0
        assert _parse_envelope(capsys.readouterr().out)["Data"]["PullRequests"] == []

    def test_other_failure_is_an_api_error(self, capsys):
        rc, _ = _run_current_branch([], _completed(rc=1, stderr="could not determine branch"))
        assert rc == 3
        envelope = _parse_envelope(capsys.readouterr().out)
        assert envelope["Error"]["Type"] == "ApiError"

    @pytest.mark.parametrize(
        "extra",
        [
            ["--owner", "o"],
            ["--repo", "r"],
            ["--label", "bug"],
            ["--author", "a"],
            ["--base", "main"],
            ["--head", "feature"],
            ["--search", "x"],
            ["--state", "all"],
        ],
    )
    def test_rejects_another_filter(self, extra, capsys):
        rc, mock_run = _run_current_branch(extra, _completed())
        assert rc == 2
        mock_run.assert_not_called()
        envelope = _parse_envelope(capsys.readouterr().out)
        assert envelope["Error"]["Type"] == "InvalidParams"

    def test_a_filtered_list_does_not_hide_the_no_pr_text(self):
        """The empty-list reading belongs to --current-branch alone."""
        with (
            patch(
                "get_pull_requests.check_gh_auth",
                return_value=GhAuthResult(GhAuthStatus.AUTHENTICATED),
            ),
            patch(
                "get_pull_requests.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="no pull requests found"),
            ),
        ):
            assert main(["--output-format", "json"]) == 3
