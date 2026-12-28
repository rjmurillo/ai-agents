"""Tests for list_issues.py skill script (issue #2110)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.lib.expectations import expect, expect_equal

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


_mod = _import_script("list_issues")
main = _mod.main
build_parser = _mod.build_parser
_lib_api = sys.modules["github_core.api"]
GhAuthResult = _lib_api.GhAuthResult
GhAuthStatus = _lib_api.GhAuthStatus
# Existing tests patch the former auth seam while exercising later paths.
_mod.assert_gh_authenticated = _mod.check_gh_auth


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


@pytest.fixture(autouse=True)
def _authenticated(monkeypatch):
    """Keep existing listing tests past the authentication preflight."""
    monkeypatch.setattr(
        _mod,
        "check_gh_auth",
        lambda: GhAuthResult(GhAuthStatus.AUTHENTICATED),
    )


def _issue(
    number=1,
    title="Issue",
    state="OPEN",
    labels=None,
    assignees=None,
    author="alice",
):
    return {
        "number": number,
        "title": title,
        "state": state,
        "labels": [{"name": n} for n in (labels or [])],
        "assignees": [{"login": a} for a in (assignees or [])],
        "author": {"login": author},
        "url": f"https://github.com/o/r/issues/{number}",
        "createdAt": "2026-01-01T00:00:00Z",
        "updatedAt": "2026-01-02T00:00:00Z",
    }


# ---------------------------------------------------------------------------
# Tests: build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_defaults(self):
        args = build_parser().parse_args([])
        assert args.state == "open"
        assert args.limit == 30
        assert args.label == ""
        assert args.assignee == ""
        assert args.milestone == ""

    def test_milestone_parsed(self):
        args = build_parser().parse_args(["--milestone", "v0.7.0"])
        assert args.milestone == "v0.7.0"

    def test_all_filters(self):
        args = build_parser().parse_args(
            [
                "--state",
                "closed",
                "--label",
                "bug,P1",
                "--author",
                "alice",
                "--assignee",
                "bob",
                "--milestone",
                "v0.7.0",
                "--limit",
                "100",
            ]
        )
        assert args.state == "closed"
        assert args.label == "bug,P1"
        assert args.author == "alice"
        assert args.assignee == "bob"
        assert args.milestone == "v0.7.0"
        assert args.limit == 100

    def test_invalid_state_rejected(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["--state", "bogus"])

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
    def test_not_authenticated_exits_4(self, capsys):
        with patch(
            "list_issues.check_gh_auth",
            return_value=GhAuthResult(GhAuthStatus.INVALID_CREDENTIALS),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 4
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Code"] == 4
        assert payload["Error"]["Type"] == "AuthError"

    def test_rate_limited_preflight_stays_api_error(self, capsys):
        """A quota failure must not become the generic auth envelope."""
        with patch(
            "list_issues.check_gh_auth",
            return_value=GhAuthResult(
                GhAuthStatus.RATE_LIMITED,
                "GraphQL: API rate limit exceeded for user ID 6811113",
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        error = json.loads(capsys.readouterr().out)["Error"]
        assert error["Code"] == 3
        assert error["Type"] == "ApiError"
        assert "rate limit" in error["Message"].lower()
        assert "gh auth login" not in error["Message"]

    def test_success_open_issues(self, capsys):
        issues = [
            _issue(1, "First", labels=["bug"], assignees=["alice"]),
            _issue(2, "Second"),
        ]
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=json.dumps(issues), rc=0),
            ),
        ):
            rc = main([])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)["Data"]["issues"]
        assert len(output) == 2
        assert output[0]["number"] == 1
        assert output[0]["labels"] == ["bug"]
        assert output[0]["assignees"] == ["alice"]
        assert output[0]["author"] == "alice"

    def test_label_filter_passes_each_label(self):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ) as mock_run,
        ):
            rc = main(["--label", "bug,P1"])
        assert rc == 0
        cmd = mock_run.call_args_list[0][0][0]
        # Each label gets its own --label flag.
        assert cmd.count("--label") == 2
        assert "bug" in cmd and "P1" in cmd

    def test_assignee_filter_passed(self):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ) as mock_run,
        ):
            main(["--assignee", "@me"])
        cmd = mock_run.call_args_list[0][0][0]
        assert "--assignee" in cmd
        assert "@me" in cmd

    def test_state_all_forwards_state_flag(self):
        # gh issue list defaults to open-only when --state is omitted,
        # so --state all must be forwarded to actually return all states.
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ) as mock_run,
        ):
            main(["--state", "all"])
        cmd = mock_run.call_args_list[0][0][0]
        assert "--state" in cmd
        assert "all" in cmd

    def _search_cmd(self, argv):
        with (
            patch("list_issues.assert_gh_authenticated"),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ) as mock_run,
        ):
            main(argv)
        return mock_run.call_args_list[0][0][0]

    def test_search_with_state_all_forwards_state(self):
        cmd = self._search_cmd(["--search", "get_pull_requests", "--state", "all"])
        assert cmd[cmd.index("--state") + 1] == "all"
        assert cmd[cmd.index("--search") + 1] == "get_pull_requests"

    def test_search_with_state_closed_forwards_state(self):
        cmd = self._search_cmd(["--search", "x", "--state", "closed"])
        assert cmd[cmd.index("--state") + 1] == "closed"

    def test_state_flag_appears_once_under_search(self):
        cmd = self._search_cmd(["--search", "x", "--state", "all"])
        assert cmd.count("--state") == 1

    def test_search_filter_ignores_other_flags(self, capsys):
        issues = [_issue(5, "Fix auth bug")]
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=json.dumps(issues), rc=0),
            ) as mock_run,
        ):
            rc = main(["--search", "fix auth", "--label", "bug", "--state", "open"])
        assert rc == 0
        cmd = mock_run.call_args[0][0]
        assert "--search" in cmd
        assert "fix auth" in cmd
        assert "--label" not in cmd
        assert "--author" not in cmd
        # --state is forwarded under --search (issue #6670); omitting it
        # makes gh fall back to its open-only default.
        assert cmd[cmd.index("--state") + 1] == "open"
        output = json.loads(capsys.readouterr().out)["Data"]["issues"]
        assert len(output) == 1

    def test_api_error_exits_3(self, capsys):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="API error"),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "ApiError"

    def test_timeout_exits_3(self, capsys):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=subprocess.TimeoutExpired(cmd="gh", timeout=30),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "Timeout"

    def test_gh_missing_exits_3(self, capsys):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=FileNotFoundError("gh"),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "ApiError"

    def test_malformed_json_exits_3(self, capsys):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="not json", rc=0),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "ApiError"

    @pytest.mark.parametrize("payload", ["null", "{}", "42", '"text"'])
    def test_non_list_root_exits_3(self, payload, capsys):
        # gh should always return a JSON array; a non-list root (null,
        # object, scalar) must map to ADR-035 exit code 3, not crash or
        # silently emit an empty list.
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=payload, rc=0),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        error = json.loads(capsys.readouterr().out)["Error"]
        assert error["Code"] == 3
        assert error["Type"] == "ApiError"

    def test_non_dict_items_skipped(self, capsys):
        # gh should never return scalars, but a malformed response must
        # not crash on attribute access.
        payload = [_issue(1, "Good"), "garbage", None, 42]
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=json.dumps(payload), rc=0),
            ),
        ):
            rc = main([])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)["Data"]["issues"]
        assert len(output) == 1
        assert output[0]["number"] == 1

    def test_null_labels_and_assignees_handled(self, capsys):
        payload = [
            {
                "number": 7,
                "title": "Null lists",
                "state": "OPEN",
                "labels": None,
                "assignees": None,
                "author": {"login": "alice"},
                "url": "https://github.com/o/r/issues/7",
                "createdAt": None,
                "updatedAt": None,
            }
        ]
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=json.dumps(payload), rc=0),
            ),
        ):
            rc = main([])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)["Data"]["issues"]
        assert output[0]["labels"] == []
        assert output[0]["assignees"] == []

    def test_empty_results(self, capsys):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ) as mock_run,
        ):
            rc = main([])
        assert rc == 0
        assert json.loads(capsys.readouterr().out)["Data"]["issues"] == []
        assert mock_run.call_args_list[1][0][0][:4] == ["gh", "api", "graphql", "-f"]

    @pytest.mark.parametrize(
        ("detail", "code", "kind"),
        [
            ("GraphQL: API rate limit exceeded for user ID 1", 3, "RateLimitError"),
            ("gh: Bad credentials (HTTP 401)", 4, "AuthError"),
        ],
    )
    def test_unverified_empty_results_fail(self, capsys, detail, code, kind):
        calls = [
            _completed(stdout="[]", rc=0),
            _completed(stderr=detail, rc=1),
        ]
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=calls,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
        assert exc.value.code == code
        error = json.loads(capsys.readouterr().out)["Error"]
        assert error["Type"] == kind
        assert "Could not verify empty issue list" in error["Message"]

    def test_invalid_limit_exits_2(self, capsys):
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--limit", "0"])
            assert exc.value.code == 2
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "InvalidParams"

    def test_repo_resolution_error_preserves_specific_message(self, capsys):
        def fail_with_message(*_args, **_kwargs):
            print("Invalid GitHub owner name: bad owner", file=sys.stderr)
            raise SystemExit(2)

        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                side_effect=fail_with_message,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 2
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "InvalidParams"
        assert payload["Error"]["Message"] == "Invalid GitHub owner name: bad owner"

    def test_missing_author_login_handled(self, capsys):
        # Defensive: gh sometimes returns a null author (deleted user).
        issues = [
            {
                "number": 9,
                "title": "Orphan",
                "state": "OPEN",
                "labels": [],
                "assignees": [],
                "author": None,
                "url": "https://github.com/o/r/issues/9",
                "createdAt": None,
                "updatedAt": None,
            }
        ]
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=json.dumps(issues), rc=0),
            ),
        ):
            rc = main([])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)["Data"]["issues"]
        assert output[0]["author"] is None


class TestMilestoneFilter:
    """--milestone forwards to gh and composes with the other filters (issue #5995)."""

    @staticmethod
    def _run(argv, stdout="[]"):
        with (
            patch("list_issues.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("subprocess.run", return_value=_completed(stdout=stdout, rc=0)) as mock_run,
        ):
            rc = main(argv)
        return rc, mock_run

    def test_milestone_forwarded_with_title(self):
        rc, mock_run = self._run(["--milestone", "v0.7.0"])
        assert rc == 0
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--milestone") + 1] == "v0.7.0"

    def test_milestone_accepts_number(self):
        _, mock_run = self._run(["--milestone", "12"])
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--milestone") + 1] == "12"

    def test_milestone_composes_with_state_label_author_assignee(self):
        _, mock_run = self._run(
            [
                "--milestone",
                "v0.7.0",
                "--state",
                "all",
                "--label",
                "bug,P2",
                "--author",
                "alice",
                "--assignee",
                "bob",
            ]
        )
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--milestone") + 1] == "v0.7.0"
        assert cmd[cmd.index("--state") + 1] == "all"
        assert cmd.count("--label") == 2
        assert cmd[cmd.index("--author") + 1] == "alice"
        assert cmd[cmd.index("--assignee") + 1] == "bob"

    def test_milestone_omitted_by_default(self):
        _, mock_run = self._run([])
        assert "--milestone" not in mock_run.call_args_list[0][0][0]

    def test_search_ignores_milestone(self):
        _, mock_run = self._run(["--search", "fix auth", "--milestone", "v0.7.0"])
        cmd = mock_run.call_args_list[0][0][0]
        assert "--search" in cmd
        assert "--milestone" not in cmd

    def test_milestone_returns_matching_issues(self, capsys):
        issues = [_issue(7, "In milestone"), _issue(8, "Also in milestone")]
        rc, _ = self._run(["--milestone", "v0.7.0"], stdout=json.dumps(issues))
        assert rc == 0
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["count"] == 2
        assert [i["number"] for i in data["issues"]] == [7, 8]

    def test_milestone_empty_result_is_verified_then_succeeds(self, capsys):
        rc, mock_run = self._run(["--milestone", "v9.9.9"])
        assert rc == 0
        assert json.loads(capsys.readouterr().out)["Data"] == {
            "issues": [],
            "count": 0,
            "truncated": False,
        }
        assert mock_run.call_args_list[1][0][0][:4] == ["gh", "api", "graphql", "-f"]

    def test_unknown_milestone_gh_failure_exits_3(self, capsys):
        with (
            patch("list_issues.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch(
                "subprocess.run",
                return_value=_completed(stderr="no milestone found with title 'nope'", rc=1),
            ),
            pytest.raises(SystemExit) as exc,
        ):
            main(["--milestone", "nope"])
        assert exc.value.code == 3
        assert "no milestone found" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Issue #4901: GraphQL rate-limit classification
# ---------------------------------------------------------------------------


class TestRateLimitClassification:
    """Issue #4901: preserve GraphQL rate-limit classification."""

    def test_graphql_rate_limit_reports_rate_limit_error(self, capsys):
        """Primary rate-limit response yields RateLimitError, not ApiError."""
        stderr = "GraphQL: API rate limit exceeded for user ID 12345 - retry after 1723612800"
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr=stderr),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "RateLimitError"
        assert "rate limit" in payload["Error"]["Message"].lower()

    def test_secondary_rate_limit_reports_rate_limit_error(self, capsys):
        """Secondary/abuse rate-limit yields RateLimitError."""
        stderr = "gh: secondary rate limit reached (HTTP 403)"
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr=stderr),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "RateLimitError"

    def test_auth_failure_reports_auth_error(self, capsys):
        """Auth failure (not rate limit) yields AuthError exit 4."""
        stderr = "gh: Resource not accessible by integration (HTTP 403)"
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr=stderr),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 4
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "AuthError"

    def test_generic_api_error_still_exits_3(self, capsys):
        """Non-rate-limit, non-auth errors still produce ApiError exit 3."""
        stderr = "gh: Could not resolve to a Repository"
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr=stderr),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "ApiError"

    def test_empty_list_verify_rate_limited_reports_rate_limit_error(self, capsys):
        """Rate limit during empty-result verification yields RateLimitError."""
        stderr = "API rate limit already exceeded for user"
        with (
            patch(
                "list_issues.assert_gh_authenticated",
            ),
            patch(
                "list_issues.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                side_effect=[
                    _completed(stdout="[]", rc=0),  # gh issue list returns empty
                    _completed(rc=1, stderr=stderr),  # verify probe hits rate limit
                ],
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main([])
            assert exc.value.code == 3
        payload = json.loads(capsys.readouterr().out)
        assert payload["Success"] is False
        assert payload["Error"]["Type"] == "RateLimitError"


# ---------------------------------------------------------------------------
# Issue #7230: truncated flag
# ---------------------------------------------------------------------------
class TestTruncatedFlag:
    """``count`` is rows returned. ``truncated`` says whether more exist."""

    def _run(self, argv, issues):
        with (
            patch("list_issues.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("subprocess.run", return_value=_completed(stdout=json.dumps(issues))) as mock_run,
        ):
            rc = main(argv)
        return rc, mock_run

    def test_asks_gh_for_one_extra_row(self):
        _, mock_run = self._run(["--limit", "5"], [_issue(1, "a")])
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--limit") + 1] == "6"

    def test_more_rows_than_limit_sets_truncated_and_trims(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 4)]
        rc, _ = self._run(["--limit", "2"], issues)
        data = json.loads(capsys.readouterr().out)["Data"]
        assert rc == 0
        assert data["truncated"] is True
        assert data["count"] == 2
        assert [i["number"] for i in data["issues"]] == [1, 2]

    def test_exactly_limit_rows_is_not_truncated(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 3)]
        self._run(["--limit", "2"], issues)
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["truncated"] is False
        assert data["count"] == 2

    def test_fewer_rows_than_limit_is_not_truncated(self, capsys):
        self._run(["--limit", "30"], [_issue(1, "only")])
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["truncated"] is False
        assert data["count"] == 1

    def test_default_limit_requests_31_and_reports_truncation(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 32)]
        _, mock_run = self._run([], issues)
        cmd = mock_run.call_args_list[0][0][0]
        data = json.loads(capsys.readouterr().out)["Data"]
        assert cmd[cmd.index("--limit") + 1] == "31"
        assert data["count"] == 30
        assert data["truncated"] is True

    def test_search_at_max_limit_does_not_request_past_the_search_cap(self):
        _, mock_run = self._run(["--limit", "1000", "--search", "is:issue"], [_issue(1, "a")])
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--limit") + 1] == "1000"

    def test_search_below_the_cap_still_asks_for_one_extra_row(self):
        _, mock_run = self._run(["--limit", "999", "--search", "is:issue"], [_issue(1, "a")])
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--limit") + 1] == "1000"

    def test_without_search_max_limit_still_asks_for_one_extra_row(self):
        _, mock_run = self._run(["--limit", "1000"], [_issue(1, "a")])
        cmd = mock_run.call_args_list[0][0][0]
        assert cmd[cmd.index("--limit") + 1] == "1001"

    def test_search_that_fills_the_cap_reports_truncated(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 1001)]
        self._run(["--limit", "1000", "--search", "is:issue"], issues)
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["count"] == 1000
        assert data["truncated"] is True

    def test_search_returning_the_cap_for_a_lower_limit_reports_truncated(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 1001)]
        self._run(["--limit", "999", "--search", "is:issue"], issues)
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["count"] == 999
        assert data["truncated"] is True

    def test_search_under_the_cap_is_not_truncated(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 4)]
        self._run(["--limit", "1000", "--search", "is:issue"], issues)
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["count"] == 3
        assert data["truncated"] is False

    def test_max_limit_without_search_is_judged_by_the_extra_row(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 1001)]
        self._run(["--limit", "1000"], issues)
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["count"] == 1000
        assert data["truncated"] is False

    def test_human_summary_mentions_truncation(self, capsys):
        issues = [_issue(n, f"i{n}") for n in range(1, 4)]
        self._run(["--limit", "2", "--output-format", "human"], issues)
        assert "truncated" in capsys.readouterr().out


@pytest.mark.parametrize("closed_at", ["2026-01-03T00:00:00Z", None])
def test_close_time_is_requested_and_returned(
    capsys: pytest.CaptureFixture[str], closed_at: str | None
) -> None:
    payload = [_issue(number=7, state="CLOSED") | {"closedAt": closed_at}]
    reply = _completed(stdout=json.dumps(payload), rc=0)
    with (
        patch("list_issues.assert_gh_authenticated"),
        patch("list_issues.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
        patch("subprocess.run", return_value=reply) as run,
    ):
        expect_equal(main(["--state", "closed"]), 0)
    command = run.call_args_list[0].args[0]
    fields = command[command.index("--json") + 1].split(",")
    expect("closedAt" in fields, f"the query does not ask for closedAt: {fields}")
    [row] = json.loads(capsys.readouterr().out)["Data"]["issues"]
    expect_equal(row["closedAt"], closed_at)
