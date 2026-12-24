"""Tests for merge_pr.py skill script."""

from __future__ import annotations

import json
import subprocess
import sys
from unittest.mock import Mock, patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(".claude/skills/github/scripts/pr/merge_pr.py")
main = _mod.main
build_parser = _mod.build_parser
get_allowed_merge_methods = _mod.get_allowed_merge_methods
validate_strategy = _mod.validate_strategy


@pytest.fixture(autouse=True)
def _stub_baseline_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """No PR here edits a baseline; test_stale_baseline_merge_scenarios.py covers that."""
    monkeypatch.setattr(_mod, "stale_baseline_reason", Mock(return_value=""))
    monkeypatch.setattr(_mod, "auto_merge_baseline_reason", Mock(return_value=""))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


# One head SHA shared by every fixture, so the readback matches the pin.
_FIXTURE_HEAD = "a" * 40


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


def _readback(
    state: str = "MERGED",
    *,
    auto: bool = False,
    merge_commit: str = "c0ffee" * 6 + "c0ff",
    merged_by: str = "octocat",
) -> str:
    """JSON for the post-merge `gh pr view --json state,mergeCommit,...` query."""
    return json.dumps(
        {
            "state": state,
            "mergeCommit": {"oid": merge_commit} if state == "MERGED" else None,
            "mergedBy": {"login": merged_by} if state == "MERGED" else None,
            "autoMergeRequest": {"enabledBy": {"login": "octocat"}} if auto else None,
            "headRefOid": _FIXTURE_HEAD,
        }
    )


_MERGED_READBACK = _readback("MERGED")
_OPEN_READBACK = _readback("OPEN")
_AUTO_READBACK = _readback("OPEN", auto=True)


def _is_readback(cmd) -> bool:
    """True for the post-merge readback query (asks for mergeCommit)."""
    return list(cmd[:3]) == ["gh", "pr", "view"] and "mergeCommit" in " ".join(cmd)


def _merge_cmd(calls) -> list[str]:
    """Return the recorded `gh pr merge` argv."""
    return next(list(c) for c in calls if list(c[:3]) == ["gh", "pr", "merge"])


# Default settings allowing all merge methods
_ALL_METHODS_ALLOWED = {
    "allow_merge_commit": True,
    "allow_squash_merge": True,
    "allow_rebase_merge": True,
}


# ---------------------------------------------------------------------------
# Tests: build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_pull_request_required(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args([])

    def test_strategy_default_is_none(self):
        """Default strategy is now None: main() resolves it against repo policy.

        Regression: #2449: hard-coded default of 'merge' violated repo
        policies that only allow squash.
        """
        args = build_parser().parse_args(["--pull-request", "50"])
        assert args.strategy is None

    def test_strategy_squash(self):
        args = build_parser().parse_args(
            [
                "--pull-request",
                "50",
                "--strategy",
                "squash",
            ]
        )
        assert args.strategy == "squash"

    def test_invalid_strategy(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args(
                [
                    "--pull-request",
                    "50",
                    "--strategy",
                    "invalid",
                ]
            )


# ---------------------------------------------------------------------------
# Tests: main
# ---------------------------------------------------------------------------


class TestMain:
    def test_not_authenticated_exits_4(self):
        with patch(
            "merge_pr.assert_gh_authenticated",
            side_effect=SystemExit(4),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "1"])
            assert exc.value.code == 4

    def test_pr_not_found_exits_3(self):
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="not found"),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "999"])
            assert exc.value.code == 3

    @pytest.mark.parametrize(
        ("stderr", "expected"),
        [
            ("GraphQL: Could not resolve to a PullRequest with the number of 999.", 3),
            ("Could not resolve host: api.github.com", 3),
        ],
    )
    def test_lookup_failure_exit_codes(self, stderr, expected):
        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr=stderr),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "999"])
            assert exc.value.code == expected

    def test_already_merged_returns_0(self, capsys):
        state_json = json.dumps(
            {
                "state": "MERGED",
                "mergeable": "",
                "mergeStateStatus": "",
                "headRefName": "f",
            }
        )
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=state_json, rc=0),
            ),
        ):
            rc = main(["--pull-request", "50"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "none"

    def test_closed_pr_exits_6(self):
        state_json = json.dumps(
            {
                "state": "CLOSED",
                "mergeable": "",
                "mergeStateStatus": "",
                "headRefName": "f",
            }
        )
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=state_json, rc=0),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 100

    def test_merge_success(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )

        def _side_effect(cmd, **kwargs):
            if _is_readback(cmd):
                return _completed(stdout=_MERGED_READBACK, rc=0)
            if cmd[:3] == ["gh", "pr", "view"]:
                return _completed(stdout=state_json, rc=0)
            if cmd[:3] == ["gh", "pr", "merge"]:
                return _completed(rc=0)
            raise AssertionError(f"unexpected subprocess.run command: {cmd!r}")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            # Explicit --strategy merge, default would resolve to squash now.
            rc = main(["--pull-request", "50", "--strategy", "merge"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "merged"
        assert output["Data"]["strategy"] == "merge"

    def test_has_hooks_merge_follows_clean_path(self, capsys):
        """HAS_HOOKS is accepted as a mergeable state like CLEAN."""
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "HAS_HOOKS",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )

        def _side_effect(cmd, **kwargs):
            if _is_readback(cmd):
                return _completed(stdout=_MERGED_READBACK, rc=0)
            if cmd[:3] == ["gh", "pr", "view"]:
                return _completed(stdout=state_json, rc=0)
            if cmd[:3] == ["gh", "pr", "merge"]:
                return _completed(rc=0)
            raise AssertionError(f"unexpected subprocess.run command: {cmd!r}")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--strategy", "squash"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "merged"

    def test_auto_merge(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "BLOCKED",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )

        def _side_effect(cmd, **kwargs):
            if _is_readback(cmd):
                return _completed(stdout=_AUTO_READBACK, rc=0)
            if cmd[:3] == ["gh", "pr", "view"]:
                return _completed(stdout=state_json, rc=0)
            if cmd[:3] == ["gh", "pr", "merge"]:
                return _completed(rc=0)
            raise AssertionError(f"unexpected subprocess.run command: {cmd!r}")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--auto"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "auto-merge-enabled"
        assert output["Data"]["state"] == "PENDING"

    def test_invalid_pr_state_json_exits_3(self, capsys):
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="not json", rc=0),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50", "--output-format", "json"])

        assert exc.value.code == 3
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is False
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "ApiError"
        assert envelope["Error"]["Message"] == ("PR #50 state response was not valid JSON")

    def test_not_mergeable_exits_6(self):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(rc=1, stderr="not mergeable")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 100

    def test_blocked_policy_without_auto_exits_6(self):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "BLOCKED",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(rc=1, stderr="BLOCKED by branch protection")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 100

    def test_blocked_policy_with_auto_succeeds(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "BLOCKED",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_AUTO_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--auto"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "auto-merge-enabled"


# ---------------------------------------------------------------------------
# Tests: UNKNOWN merge state rejection (issue #2637)
# ---------------------------------------------------------------------------


class TestUnknownMergeStateRejection:
    """Reject UNKNOWN mergeable / mergeStateStatus before a direct merge.

    Issue #2637: GitHub reports mergeable=UNKNOWN / mergeStateStatus=UNKNOWN
    while recalculating mergeability after a base update. The completion gate
    (test_pr_merge_ready.py) rejects this state ("Merge status is being
    calculated"), but merge_pr.py merged anyway. A direct (non --auto) merge
    must reject the UNKNOWN state with ADR-035 exit code 3 (external/transient).
    --auto defers to GitHub's own gate and is exempt.
    """

    def test_unknown_mergeable_without_auto_exits_3(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "UNKNOWN",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        calls = []

        def _side_effect(*args, **kwargs):
            calls.append(args[0] if args else kwargs.get("args", []))
            return _completed(stdout=state_json, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50", "--output-format", "json"])
            assert exc.value.code == 3
        # Only the state fetch ran; no merge was attempted.
        assert len(calls) == 1
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is False
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "ApiError"
        assert "calculated" in envelope["Error"]["Message"].lower()

    def test_unknown_merge_state_status_without_auto_exits_3(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "UNKNOWN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )

        def _side_effect(*args, **kwargs):
            return _completed(stdout=state_json, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 3

    def test_unknown_mergeable_with_auto_succeeds(self, capsys):
        """--auto defers to GitHub's gate; UNKNOWN must not block it."""
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "UNKNOWN",
                "mergeStateStatus": "UNKNOWN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_AUTO_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--auto"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "auto-merge-enabled"

    def test_ready_state_without_auto_merges(self, capsys):
        """READY (MERGEABLE/CLEAN) still merges directly; no false block."""
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_MERGED_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--strategy", "squash"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["action"] == "merged"


# ---------------------------------------------------------------------------
# Tests: get_allowed_merge_methods
# ---------------------------------------------------------------------------


class TestGetAllowedMergeMethods:
    def test_returns_settings_on_success(self):
        settings = json.dumps(
            {
                "allow_merge_commit": True,
                "allow_squash_merge": True,
                "allow_rebase_merge": False,
            }
        )
        with patch(
            "subprocess.run",
            return_value=_completed(stdout=settings, rc=0),
        ):
            result = get_allowed_merge_methods("o/r")
        assert result["allow_rebase_merge"] is False

    def test_raises_on_api_failure_without_stderr_noise(self, capsys):
        with patch(
            "subprocess.run",
            return_value=_completed(rc=1, stderr="error"),
        ):
            with pytest.raises(RuntimeError) as exc:
                get_allowed_merge_methods("o/r")
            assert "Failed to query repository settings" in str(exc.value)
        assert capsys.readouterr().err == ""

    def test_raises_on_invalid_json(self):
        with patch(
            "subprocess.run",
            return_value=_completed(stdout="not-json", rc=0),
        ):
            with pytest.raises(ValueError) as exc:
                get_allowed_merge_methods("o/r")
            assert "Failed to decode JSON" in str(exc.value)


# ---------------------------------------------------------------------------
# Tests: validate_strategy
# ---------------------------------------------------------------------------


class TestValidateStrategy:
    def test_empty_settings_rejects_strategy(self):
        """Empty settings should reject strategies by defaulting to False."""
        with pytest.raises(SystemExit) as exc:
            validate_strategy("merge", {}, "o/r", "auto")
        assert exc.value.code == 1

    def test_allowed_strategy_passes(self):
        settings = {
            "allow_merge_commit": True,
            "allow_squash_merge": True,
            "allow_rebase_merge": False,
        }
        validate_strategy("squash", settings, "o/r", "auto")

    def test_disallowed_strategy_exits_1(self):
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": True,
            "allow_rebase_merge": False,
        }
        with pytest.raises(SystemExit) as exc:
            validate_strategy("merge", settings, "o/r", "auto")
        assert exc.value.code == 1

    def test_disallowed_strategy_emits_json_envelope(self, capsys):
        """Regression: #2449: must emit JSON envelope on stdout, not plain text on stderr.

        Before the fix, validate_strategy called error_and_exit which
        printed to stderr and produced no JSON on stdout, breaking
        consumers that pipe to json.loads.
        """
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": True,
            "allow_rebase_merge": False,
        }
        with pytest.raises(SystemExit) as exc:
            validate_strategy("merge", settings, "o/r", "json")
        assert exc.value.code == 1
        captured = capsys.readouterr()
        envelope = json.loads(captured.out)
        assert envelope["Success"] is False
        assert envelope["Error"]["Code"] == 1
        assert envelope["Error"]["Type"] == "InvalidParams"
        assert "merge" in envelope["Error"]["Message"]
        assert "squash" in envelope["Error"]["Message"]
        assert "Metadata" in envelope
        assert envelope["Metadata"]["Script"] == "merge_pr.py"

    def test_missing_strategy_rejected_when_repo_allows_none(self):
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": False,
            "allow_rebase_merge": False,
        }
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=settings,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 1

    def test_rebase_strategy_rejected(self):
        settings = {
            "allow_merge_commit": True,
            "allow_squash_merge": True,
            "allow_rebase_merge": False,
        }
        with pytest.raises(SystemExit) as exc:
            validate_strategy("rebase", settings, "o/r", "auto")
        assert exc.value.code == 1

    def test_rebase_strategy_allowed(self):
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": False,
            "allow_rebase_merge": True,
        }
        validate_strategy("rebase", settings, "o/r", "auto")


# ---------------------------------------------------------------------------
# Tests: resolve_default_strategy (issue #2449)
# ---------------------------------------------------------------------------


resolve_default_strategy = _mod.resolve_default_strategy


class TestResolveDefaultStrategy:
    """Auto-pick a strategy when --strategy is omitted (issue #2449).

    The previous behavior hard-coded 'merge' as the default, which fails
    on repos that disallow merge commits. The new behavior consults the
    repo's allowed merge methods and picks the single allowed strategy
    when there is one obvious choice, or falls back to 'squash' when
    multiple are allowed (squash is the safest, most-portable default).
    """

    def test_single_allowed_method_squash(self):
        """Repo allows only squash → resolve to squash."""
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": True,
            "allow_rebase_merge": False,
        }
        assert resolve_default_strategy(settings) == "squash"

    def test_single_allowed_method_rebase(self):
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": False,
            "allow_rebase_merge": True,
        }
        assert resolve_default_strategy(settings) == "rebase"

    def test_single_allowed_method_merge(self):
        settings = {
            "allow_merge_commit": True,
            "allow_squash_merge": False,
            "allow_rebase_merge": False,
        }
        assert resolve_default_strategy(settings) == "merge"

    def test_multiple_allowed_prefers_squash(self):
        """When repo allows multiple, prefer squash (cleanest history)."""
        settings = {
            "allow_merge_commit": True,
            "allow_squash_merge": True,
            "allow_rebase_merge": True,
        }
        assert resolve_default_strategy(settings) == "squash"

    def test_merge_and_rebase_allowed_prefers_merge(self):
        """If squash is disallowed but merge is allowed, prefer merge."""
        settings = {
            "allow_merge_commit": True,
            "allow_squash_merge": False,
            "allow_rebase_merge": True,
        }
        assert resolve_default_strategy(settings) == "merge"

    def test_none_allowed_returns_none(self):
        """If no methods are allowed, return None (caller errors)."""
        settings = {
            "allow_merge_commit": False,
            "allow_squash_merge": False,
            "allow_rebase_merge": False,
        }
        assert resolve_default_strategy(settings) is None


# ---------------------------------------------------------------------------
# Tests: default-strategy integration (issue #2449)
# ---------------------------------------------------------------------------


class TestDefaultStrategyIntegration:
    """End-to-end: omitting --strategy on rjmurillo/ai-agents picks squash."""

    def test_omitted_strategy_picks_squash_on_squash_only_repo(self, capsys):
        """Reproduces rjmurillo/ai-agents (squash-only) scenario."""
        squash_only = {
            "allow_merge_commit": False,
            "allow_squash_merge": True,
            "allow_rebase_merge": False,
        }
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        merge_calls = []

        def _side_effect(*args, **kwargs):
            merge_calls.append(args[0] if args else kwargs.get("args", []))
            if len(merge_calls) == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_MERGED_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="rjmurillo", repo="ai-agents"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=squash_only,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "2444"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is True
        assert output["Data"]["strategy"] == "squash"
        merge_cmd = _merge_cmd(merge_calls)
        assert "--squash" in merge_cmd

    def test_explicit_strategy_skips_settings_discovery(self):
        pr_data = {
            "state": "OPEN",
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "headRefName": "feature",
            "headRefOid": _FIXTURE_HEAD,
        }
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="rjmurillo", repo="ai-agents"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
            ) as settings,
            patch(
                "merge_pr._fetch_pr_state",
                return_value=pr_data,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=_MERGED_READBACK),
            ),
            patch(
                "merge_pr.write_skill_output",
            ),
        ):
            rc = main(["--pull-request", "2444", "--strategy", "merge"])

        assert rc == 0
        settings.assert_not_called()


# ---------------------------------------------------------------------------
# Tests: success envelope wrapping (issue #2449)
# ---------------------------------------------------------------------------


class TestSuccessEnvelope:
    """All success paths emit the standard JSON envelope per ADR-056."""

    def test_already_merged_uses_envelope(self, capsys):
        state_json = json.dumps(
            {
                "state": "MERGED",
                "mergeable": "",
                "mergeStateStatus": "",
                "headRefName": "f",
            }
        )
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=state_json, rc=0),
            ),
        ):
            rc = main(["--pull-request", "50", "--output-format", "json"])
        assert rc == 0
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is True
        assert envelope["Data"]["action"] == "none"
        assert envelope["Error"] is None

    def test_merge_success_uses_envelope(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_MERGED_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--output-format", "json"])
        assert rc == 0
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is True
        assert envelope["Data"]["action"] == "merged"


# ---------------------------------------------------------------------------
# Tests: error envelope wrapping (issue #2449)
# ---------------------------------------------------------------------------


class TestErrorEnvelope:
    """All error paths emit the standard JSON envelope per ADR-056."""

    def test_pr_not_found_uses_envelope(self, capsys):
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="not found"),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "999", "--output-format", "json"])
            assert exc.value.code == 3
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is False
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "NotFound"

    def test_closed_pr_uses_envelope(self, capsys):
        state_json = json.dumps(
            {
                "state": "CLOSED",
                "mergeable": "",
                "mergeStateStatus": "",
                "headRefName": "f",
            }
        )
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout=state_json, rc=0),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50", "--output-format", "json"])
            assert exc.value.code == 100
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is False
        assert envelope["Error"]["Code"] == 100
        assert envelope["Error"]["Type"] == "General"

    def test_not_mergeable_uses_envelope(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(rc=1, stderr="not mergeable")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50", "--output-format", "json"])
            assert exc.value.code == 100
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Success"] is False
        assert envelope["Error"]["Code"] == 100


# ---------------------------------------------------------------------------
# Tests: additional main scenarios
# ---------------------------------------------------------------------------


class TestMainAdditional:
    def test_merge_generic_failure_exits_3(self):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(rc=1, stderr="unknown error")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 3

    def test_conflicts_keyword_exits_6(self):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "CONFLICTING",
                "mergeStateStatus": "DIRTY",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        call_count = 0

        def _side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(rc=1, stderr="conflicts must be resolved")

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 100

    def test_delete_branch_flag(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        calls = []

        def _side_effect(*args, **kwargs):
            calls.append(args[0] if args else kwargs.get("args", []))
            if len(calls) == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_MERGED_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(["--pull-request", "50", "--delete-branch"])
        assert rc == 0
        merge_cmd = _merge_cmd(calls)
        assert "--delete-branch" in merge_cmd
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["branch_deleted"] is True

    def test_pr_view_non_not_found_error_exits_3(self):
        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                return_value=_completed(rc=1, stderr="internal server error"),
            ),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
            assert exc.value.code == 3

    def test_subject_and_body_passed(self, capsys):
        state_json = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
                "headRefName": "feature",
                "headRefOid": _FIXTURE_HEAD,
            }
        )
        calls = []

        def _side_effect(*args, **kwargs):
            calls.append(args[0] if args else kwargs.get("args", []))
            if len(calls) == 1:
                return _completed(stdout=state_json, rc=0)
            return _completed(stdout=_MERGED_READBACK, rc=0)

        with (
            patch(
                "merge_pr.assert_gh_authenticated",
            ),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "merge_pr.get_allowed_merge_methods",
                return_value=_ALL_METHODS_ALLOWED,
            ),
            patch(
                "subprocess.run",
                side_effect=_side_effect,
            ),
        ):
            rc = main(
                [
                    "--pull-request",
                    "50",
                    "--subject",
                    "Custom subject",
                    "--body",
                    "Custom body",
                ]
            )
        assert rc == 0
        merge_cmd = _merge_cmd(calls)
        assert "--subject" in merge_cmd
        assert "Custom subject" in merge_cmd
        assert "--body" in merge_cmd
        assert "Custom body" in merge_cmd


# ---------------------------------------------------------------------------
# Tests: REST retry on BLOCKED (issue #4362)
# ---------------------------------------------------------------------------


class TestRestRetryOnBlocked:
    """GraphQL BLOCKED failure triggers a REST PUT retry (issue #4362)."""

    _STATE = json.dumps(
        {
            "state": "OPEN",
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "BLOCKED",
            "headRefName": "feature",
            "headRefOid": _FIXTURE_HEAD,
        }
    )

    def _make_side_effect(
        self,
        graphql_fail_stderr: str,
        rest_rc: int,
        rest_stdout: str = "",
        readback: str = _MERGED_READBACK,
    ):
        """Return a side_effect callable with call-order tracking."""
        calls = []

        def _side(cmd, **kwargs):
            calls.append(cmd)
            # call 0: gh pr view (state fetch)
            if len(calls) == 1:
                return _completed(stdout=self._STATE, rc=0)
            # call 1: gh pr merge (GraphQL path, BLOCKED)
            if len(calls) == 2:
                return _completed(rc=1, stderr=graphql_fail_stderr)
            # call 2: gh api -X PUT (REST retry)
            if len(calls) == 3:
                return _completed(rc=rest_rc, stdout=rest_stdout)
            # call 3: post-merge readback
            return _completed(stdout=readback, rc=0)

        return _side, calls

    def _patch_env(self, side_effect):
        return (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=side_effect),
        )

    def test_blocked_retries_rest_and_succeeds(self, capsys):
        rest_body = json.dumps({"merged": True, "sha": _FIXTURE_HEAD})
        side, calls = self._make_side_effect(
            "BLOCKED by branch protection",
            rest_rc=0,
            rest_stdout=rest_body,
        )
        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=side),
        ):
            rc = main(["--pull-request", "50", "--strategy", "squash"])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["Data"]["state"] == "MERGED"
        assert out["Data"]["action"] == "merged"
        # Four subprocess calls: state fetch, gh pr merge, gh api REST, readback
        assert len(calls) == 4

    def test_blocked_rest_also_fails_exits_6(self):
        side, calls = self._make_side_effect(
            "BLOCKED by branch protection",
            rest_rc=1,
            rest_stdout="",
            readback=_OPEN_READBACK,
        )
        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=side),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
        assert exc.value.code == 100
        # State fetch, gh pr merge, REST, recovery readback (still OPEN).
        assert len(calls) == 4

    def test_blocked_rest_uses_head_sha(self):
        rest_body = json.dumps({"merged": True, "sha": _FIXTURE_HEAD})
        side, calls = self._make_side_effect(
            "BLOCKED by branch protection",
            rest_rc=0,
            rest_stdout=rest_body,
        )
        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=side),
        ):
            main(["--pull-request", "50", "--strategy", "squash"])
        rest_cmd = calls[2]
        assert any(_FIXTURE_HEAD in str(part) for part in rest_cmd)

    def test_not_mergeable_does_not_retry(self):
        """'not mergeable' errors must not trigger a REST retry."""

        def _side(cmd, **kwargs):
            if "pr" in cmd and "view" in cmd:
                return _completed(stdout=self._STATE, rc=0)
            return _completed(rc=1, stderr="PR is not mergeable")

        calls = []

        def _side_tracked(cmd, **kwargs):
            calls.append(cmd)
            return _side(cmd, **kwargs)

        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=_side_tracked),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50"])
        assert exc.value.code == 100
        # State fetch, gh pr merge, then the readback; never a REST retry.
        assert not any(c[:2] == ["gh", "api"] for c in calls)
        assert len(calls) == 3

    def test_auto_does_not_retry_on_blocked(self):
        """--auto bypasses BLOCKED handling; no REST retry."""
        calls = []

        def _side(cmd, **kwargs):
            calls.append(cmd)
            if _is_readback(cmd):
                return _completed(stdout=_AUTO_READBACK, rc=0)
            if "view" in cmd:
                return _completed(stdout=self._STATE, rc=0)
            return _completed(rc=0)

        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=_side),
        ):
            rc = main(["--pull-request", "50", "--auto"])
        assert rc == 0
        # State fetch, gh pr merge, readback; no REST retry
        assert len(calls) == 3


# ---------------------------------------------------------------------------
# Tests: BLOCKED REST retry without merged=true in the body (issue #5473)
# ---------------------------------------------------------------------------


class TestBlockedRestMergedStateFallback:
    """A REST success without merged=true is settled by the PR's own state."""

    _STATE = TestRestRetryOnBlocked._STATE

    def _run(self, rest_stdout: str, view_state: str, view_rc: int = 0, readback=_OPEN_READBACK):
        calls = []

        def _side(cmd, **kwargs):
            calls.append(cmd)
            if len(calls) == 1:
                return _completed(stdout=self._STATE)
            if len(calls) == 2:
                return _completed(rc=1, stderr="Pull request is BLOCKED")
            if len(calls) == 3:
                return _completed(stdout=rest_stdout)
            if _is_readback(cmd):
                return _completed(stdout=readback)
            if list(cmd[:2]) == ["gh", "api"]:
                return _completed(rc=1, stderr="rest fallback unscripted")
            return _completed(rc=view_rc, stdout=view_state)

        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=_side),
        ):
            return main(["--pull-request", "50", "--strategy", "squash"])

    def test_missing_merged_flag_with_merged_state_succeeds(self):
        assert self._run("{}", json.dumps({"state": "MERGED"}), readback=_MERGED_READBACK) == 0

    def test_unparseable_rest_body_with_merged_state_succeeds(self):
        rc = self._run("Accepted", json.dumps({"state": "MERGED"}), readback=_MERGED_READBACK)
        assert rc == 0

    def test_missing_merged_flag_with_open_state_exits_6(self):
        with pytest.raises(SystemExit) as exc:
            self._run("{}", json.dumps({"state": "OPEN"}))
        assert exc.value.code == 100

    @pytest.mark.parametrize("view_state", ["not json", "[]"])
    def test_unreadable_state_is_not_a_merge(self, view_state):
        with pytest.raises(SystemExit) as exc:
            self._run("{}", view_state)
        assert exc.value.code == 100

    def test_failed_state_query_is_not_a_merge(self):
        with pytest.raises(SystemExit) as exc:
            self._run("{}", "", view_rc=1)
        assert exc.value.code == 100


# ---------------------------------------------------------------------------
# Tests: asynchronous merge for stacked PRs (issue #5473)
# ---------------------------------------------------------------------------


_STACK_ERROR = (
    "GraphQL: This pull request is part of a stack and must be merged using the "
    "asynchronous merge REST API. For more information, see "
    "https://docs.github.com/rest/pulls/pulls#merge-a-pull-request-asynchronously "
    "(mergePullRequest)\n"
)

_UUID = "851cb7ea-4b8b-4a18-a588-bcc4654176f7"


def _async_body(status: str, uuid: str | None = _UUID, message: str = "") -> str:
    details: dict[str, str] = {"message": message or f"status {status}"}
    if uuid:
        details["uuid"] = uuid
    return json.dumps({"status": status, "details": details})


def _sha(number: int, salt: int = 0) -> str:
    """A distinct valid 40-hex head SHA per member; salt makes a moved head."""
    return f"{number + salt * 1000:040x}"


def _member(number: int, state: str = "open", salt: int = 0, merged: bool | None = None) -> dict:
    """A stack listing entry. A ``closed`` member is merged unless ``merged=False``.

    GitHub keeps a merged member listed with state ``closed`` and a ``merged_at``
    (measured on stack #5472), so that is the default shape of a closed member.
    """
    is_merged = state == "closed" if merged is None else merged
    return {
        "number": number,
        "state": state,
        "draft": False,
        "merged_at": "2026-09-02T03:48:13Z" if is_merged else None,
        "head": {"ref": f"branch-{number}", "sha": _sha(number, salt)},
    }


class _StackGh:
    """Route subprocess.run for the stacked-PR merge path and record every argv.

    members: the stack listing, bottom first. The requested PR is 50.
    listings: successive stack listings (each a members list); the last repeats.
        Overrides members. Read 1 is the gate snapshot, read 2 the pre-PUT
        re-check, read 3 the post-merge check.
    put: the merge-async PUT result (CompletedProcess or exception).
    polls: successive merge-async status GET results; the last repeats.
    readiness: per-member CompletedProcess or exception from the completion gate.
    api_get: per-endpoint-suffix override for the lookups (CompletedProcess).
    """

    def __init__(
        self,
        *,
        members=None,
        listings=None,
        pr_body=None,
        put=None,
        polls=None,
        readiness=None,
        readback=None,
        api_get=None,
    ):
        default = members if members is not None else [_member(40, "closed"), _member(50)]
        self.listings = list(listings) if listings is not None else [default]
        self.pr_body = (
            pr_body if pr_body is not None else {"stack": {"number": 9, "position": 2, "size": 2}}
        )
        self.put = put if put is not None else _completed(stdout=_async_body("pending"))
        self.polls = list(
            polls if polls is not None else [_completed(stdout=_async_body("merged"))]
        )
        self.readiness = readiness or {}
        self.readback = readback
        self.api_get = api_get or {}
        self.calls: list[list[str]] = []

    def __call__(self, cmd, **kwargs):
        cmd = [str(part) for part in cmd]
        self.calls.append(cmd)
        if cmd[0] == sys.executable:
            return self._readiness(cmd)
        if cmd[:2] == ["gh", "api"]:
            return self._api(cmd)
        if _is_readback(cmd):
            return _completed(stdout=self._readback_body())
        if cmd[:3] == ["gh", "pr", "view"]:
            return _completed(stdout=_pr_state())
        if cmd[:3] == ["gh", "pr", "merge"]:
            return _completed(rc=1, stderr=_STACK_ERROR)
        raise AssertionError(f"unexpected command: {cmd!r}")

    def _readback_body(self) -> str:
        """Explicit readback, else MERGED only once a merge-async PUT was sent."""
        if self.readback is not None:
            return self.readback
        return _MERGED_READBACK if self.puts() else _OPEN_READBACK

    def _readiness(self, cmd):
        member = int(cmd[cmd.index("--pull-request") + 1])
        outcome = self.readiness.get(member, _completed(rc=0))
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def _api(self, cmd):
        path = next(part for part in cmd if part.startswith("repos/"))
        for suffix, outcome in self.api_get.items():
            if path.endswith(suffix):
                if isinstance(outcome, BaseException):
                    raise outcome
                return outcome
        if "-X" in cmd:
            assert path.endswith("/merge-async"), f"sync merge endpoint used: {path}"
            if isinstance(self.put, BaseException):
                raise self.put
            return self.put
        if "/merge-async/" in path:
            outcome = self.polls.pop(0) if len(self.polls) > 1 else self.polls[0]
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        if "/stacks/" in path:
            listing = self.listings.pop(0) if len(self.listings) > 1 else self.listings[0]
            return _completed(stdout=json.dumps({"pull_requests": listing}))
        return _completed(stdout=json.dumps(self.pr_body))

    def puts(self) -> list[list[str]]:
        return [c for c in self.calls if "-X" in c]

    def readiness_checked(self) -> list[int]:
        return [int(c[c.index("--pull-request") + 1]) for c in self.calls if c[0] == sys.executable]

    def polled(self) -> list[list[str]]:
        return [c for c in self.calls if any("/merge-async/" in part for part in c)]


def _stack_reads(fake: _StackGh) -> list[list[str]]:
    """The stack listing reads the fake saw."""
    return [c for c in fake.calls if c[:2] == ["gh", "api"] and any("/stacks/" in p for p in c)]


def _run_stack(fake: _StackGh, capsys, argv=None):
    """Run main() against fake with sleeping disabled; return (exit_code, envelope)."""
    code = 0
    with (
        patch("merge_pr.assert_gh_authenticated"),
        patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
        patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
        patch("subprocess.run", side_effect=fake),
        patch.object(_mod.time, "sleep"),
    ):
        try:
            code = main(["--pull-request", "50", "--strategy", "squash", *(argv or [])])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, json.loads(capsys.readouterr().out)


class TestAsyncMergeForStack:
    """A stack refusal goes to merge-async, never the synchronous endpoint (issue #5473)."""

    def test_pending_then_merged_succeeds(self, capsys):
        fake = _StackGh(
            polls=[
                _completed(stdout=_async_body("pending")),
                _completed(stdout=_async_body("merged")),
            ]
        )
        code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["state"] == "MERGED"
        assert len(fake.polled()) == 2

    def test_put_carries_version_header_pin_method_and_action(self, capsys):
        fake = _StackGh()
        _run_stack(fake, capsys)
        (put,) = fake.puts()
        assert put[put.index("-H") + 1] == "X-GitHub-Api-Version: 2026-03-10"
        assert "repos/o/r/pulls/50/merge-async" in put
        assert f"sha={_FIXTURE_HEAD}" in put
        assert "merge_method=squash" in put
        assert "merge_action=direct_merge" in put
        assert not any(part.startswith("commit_") for part in put)

    def test_put_uses_expected_head_sha_pin(self, capsys):
        fake = _StackGh()
        _run_stack(fake, capsys, ["--expected-head-sha", _FIXTURE_HEAD])
        (put,) = fake.puts()
        assert f"sha={_FIXTURE_HEAD}" in put

    def test_subject_and_body_become_commit_fields(self, capsys):
        fake = _StackGh()
        _run_stack(fake, capsys, ["--subject", "feat: x", "--body", "details"])
        (put,) = fake.puts()
        assert "commit_title=feat: x" in put
        assert "commit_message=details" in put

    def test_never_calls_the_synchronous_endpoint(self, capsys):
        fake = _StackGh()
        _run_stack(fake, capsys)
        sync = [c for c in fake.puts() if any(p.endswith("/pulls/50/merge") for p in c)]
        assert sync == []

    def test_immediate_merged_body_skips_polling(self, capsys):
        fake = _StackGh(put=_completed(stdout=_async_body("merged")))
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        assert fake.polled() == []

    def test_merged_downstack_member_needs_no_readiness_check(self, capsys):
        fake = _StackGh()
        _run_stack(fake, capsys)
        # Only the target is gated; the merged member below it is not.
        assert fake.readiness_checked() == [50]

    def test_readiness_gate_is_told_the_head_each_member_was_pinned_to(self, capsys):
        fake = _StackGh(members=[_member(40), _member(50)])
        _run_stack(fake, capsys)
        gates = {
            int(c[c.index("--pull-request") + 1]): c[c.index("--expected-head-sha") + 1]
            for c in fake.calls
            if c[0] == sys.executable
        }
        assert gates == {40: _sha(40), 50: _FIXTURE_HEAD}

    def test_closed_member_without_merged_at_fails_closed(self, capsys):
        fake = _StackGh(members=[_member(40, "closed", merged=False), _member(50)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert fake.readiness_checked() == []
        message = json.dumps(env)
        assert "#40" in message
        assert "closed without being merged" in message

    def test_closed_member_with_merged_at_is_skipped_by_the_gate(self, capsys):
        fake = _StackGh(members=[_member(40, "closed", merged=True), _member(50)])
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        assert fake.readiness_checked() == [50]

    @pytest.mark.parametrize("merged_at", [7, True, ["2026-09-02"], {"a": 1}])
    def test_member_with_a_mistyped_merged_at_fails_closed(self, capsys, merged_at):
        member = _member(40, "closed")
        member["merged_at"] = merged_at
        fake = _StackGh(members=[member, _member(50)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "merged_at" in json.dumps(env)

    def test_closed_member_without_a_merged_at_key_fails_closed(self, capsys):
        member = _member(40, "closed")
        del member["merged_at"]
        fake = _StackGh(members=[member, _member(50)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert "closed without being merged" in json.dumps(env)

    def test_ready_open_downstack_member_is_checked_then_merge_proceeds(self, capsys):
        fake = _StackGh(members=[_member(40), _member(50), _member(60)])
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        # The member below PR 50 and PR 50 itself are gated; PR 60 above it is not merged.
        assert sorted(fake.readiness_checked()) == [40, 50]
        assert len(fake.puts()) == 1

    def test_readiness_check_targets_the_completion_gate_script(self, capsys):
        fake = _StackGh(members=[_member(40), _member(50)])
        _run_stack(fake, capsys)
        gate = next(c for c in fake.calls if c[0] == sys.executable)
        assert gate[1].endswith("test_pr_merge_ready.py")
        assert gate[gate.index("--owner") + 1] == "o"
        assert gate[gate.index("--repo") + 1] == "r"

    def test_unready_downstack_member_aborts_before_the_put(self, capsys):
        fake = _StackGh(
            members=[_member(40), _member(41), _member(50)],
            readiness={41: _completed(rc=1, stderr="  - 2 unresolved review threads")},
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        message = json.dumps(env)
        assert "#41" in message
        assert "#40" not in message
        assert "unresolved review threads" in message
        assert "No merge attempted" in message

    def test_target_alone_in_the_stack_is_gated(self, capsys):
        fake = _StackGh(members=[_member(50)])
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        assert fake.readiness_checked() == [50]
        assert len(fake.puts()) == 1

    def test_unready_target_aborts_before_the_put(self, capsys):
        fake = _StackGh(
            members=[_member(40, "closed"), _member(50)],
            readiness={50: _completed(rc=1, stderr="  - 3 failing required checks")},
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        message = json.dumps(env)
        assert "#50" in message
        assert "failing required checks" in message
        assert "No merge attempted" in message

    def test_target_readiness_that_cannot_run_fails_closed(self, capsys):
        fake = _StackGh(readiness={50: _completed(rc=3, stderr="API error")})
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "could not run (exit 3)" in json.dumps(env)

    def test_downstack_and_target_failures_are_both_reported(self, capsys):
        fake = _StackGh(
            members=[_member(40), _member(50)],
            readiness={
                40: _completed(rc=1, stderr="unresolved threads"),
                50: _completed(rc=1, stderr="failing checks"),
            },
        )
        code, env = _run_stack(fake, capsys)
        message = json.dumps(env)
        assert code == 100
        assert "#40" in message
        assert "#50" in message

    def test_downstack_head_moved_after_the_gate_aborts_before_the_put(self, capsys):
        fake = _StackGh(
            listings=[
                [_member(40), _member(50)],
                [_member(40, salt=1), _member(50)],
            ]
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        message = json.dumps(env)
        assert "#40" in message
        assert "head moved" in message
        assert "No merge attempted" in message

    def test_downstack_member_added_after_the_gate_aborts_before_the_put(self, capsys):
        fake = _StackGh(
            listings=[
                [_member(40, "closed"), _member(50)],
                [_member(40), _member(50)],
            ]
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "#40" in json.dumps(env)

    def test_unchanged_heads_on_the_recheck_let_the_merge_proceed(self, capsys):
        fake = _StackGh(listings=[[_member(40), _member(50)]])
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        assert len(fake.puts()) == 1

    def test_head_moved_after_the_merge_is_not_reported_as_success(self, capsys):
        fake = _StackGh(
            listings=[
                [_member(40), _member(50)],
                [_member(40), _member(50)],
                [_member(40, "closed", salt=1), _member(50, "closed")],
            ]
        )
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert len(fake.puts()) == 1
        message = json.dumps(env)
        assert "#40" in message
        assert "unreviewed" in message
        assert env["Data"].get("state") != "MERGED"

    def test_unreadable_listing_after_the_merge_is_not_reported_as_success(self, capsys):
        fake = _StackGh(members=[_member(40), _member(50)])
        original_api = fake._api
        reads = {"stacks": 0}

        def flaky(cmd):
            path = next(part for part in cmd if part.startswith("repos/"))
            if "/stacks/" in path:
                reads["stacks"] += 1
                if reads["stacks"] >= 3:
                    return _completed(rc=1, stderr="HTTP 502")
            return original_api(cmd)

        fake._api = flaky
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert len(fake.puts()) == 1
        assert "unverified" in json.dumps(env)

    @pytest.mark.parametrize("head", [None, {}, {"sha": None}, {"sha": "abc"}, {"sha": 7}, "x"])
    def test_open_downstack_member_without_a_valid_head_sha_fails_closed(self, capsys, head):
        member = _member(40)
        if head is None:
            del member["head"]
        else:
            member["head"] = head
        fake = _StackGh(members=[member, _member(50)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert fake.readiness_checked() == []
        assert "#40" in json.dumps(env)

    def test_member_without_a_state_fails_closed(self, capsys):
        member = _member(40)
        del member["state"]
        fake = _StackGh(members=[member, _member(50)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "state" in json.dumps(env)

    @pytest.mark.parametrize("state", [None, 1, True, ["open"]])
    def test_member_with_a_mistyped_state_fails_closed(self, capsys, state):
        member = _member(40)
        member["state"] = state
        fake = _StackGh(members=[member, _member(50)])
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []

    @pytest.mark.parametrize("number", [None, "40", 4.5, True, [40]])
    def test_member_with_a_missing_or_mistyped_number_fails_closed(self, capsys, number):
        member = _member(40)
        member["number"] = number
        fake = _StackGh(members=[member, _member(50)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "number" in json.dumps(env)

    def test_member_without_a_number_key_fails_closed(self, capsys):
        member = _member(40)
        del member["number"]
        fake = _StackGh(members=[member, _member(50)])
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []

    def test_non_object_member_fails_closed(self, capsys):
        fake = _StackGh(members=[_member(40), "garbage", _member(50)])
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []

    @pytest.mark.parametrize("state", ["OPEN", "Open", "draft", "merged", "CLOSED", ""])
    def test_any_state_other_than_exactly_closed_is_gated(self, capsys, state):
        fake = _StackGh(
            members=[_member(40, state), _member(50)],
            readiness={40: _completed(rc=1, stderr="not ready")},
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert 40 in fake.readiness_checked()
        assert "#40" in json.dumps(env)

    def test_malformed_member_above_the_target_fails_closed(self, capsys):
        member = _member(60)
        member["number"] = None
        fake = _StackGh(members=[_member(40, "closed"), _member(50), member])
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []

    def test_readiness_check_that_cannot_run_fails_closed(self, capsys):
        fake = _StackGh(
            members=[_member(40), _member(50)],
            readiness={40: _completed(rc=3, stderr="API error")},
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "could not run (exit 3)" in json.dumps(env)

    def test_readiness_check_timeout_fails_closed(self, capsys):
        fake = _StackGh(
            members=[_member(40), _member(50)],
            readiness={40: subprocess.TimeoutExpired(["python"], 180)},
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "timed out" in json.dumps(env)

    def test_pr_without_stack_object_fails_closed(self, capsys):
        fake = _StackGh(pr_body={"number": 50})
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "reports no stack" in json.dumps(env)

    def test_pr_missing_from_stack_listing_fails_closed(self, capsys):
        fake = _StackGh(members=[_member(40), _member(60)])
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        assert "not in the member list" in json.dumps(env)

    def test_malformed_member_list_fails_closed(self, capsys):
        fake = _StackGh(
            api_get={"/stacks/9": _completed(stdout=json.dumps({"pull_requests": "nope"}))}
        )
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []

    @pytest.mark.parametrize(
        ("lookup", "expected"),
        [
            (_completed(rc=1, stderr="HTTP 500"), "failed"),
            (_completed(stdout="not json"), "invalid JSON"),
            (_completed(stdout="[]"), "did not return a JSON object"),
            (subprocess.TimeoutExpired(["gh"], 30), "timed out"),
        ],
    )
    def test_unreadable_stack_lookup_fails_closed(self, capsys, lookup, expected):
        fake = _StackGh(api_get={"/pulls/50": lookup})
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert fake.puts() == []
        assert expected in json.dumps(env)

    def test_put_refusal_exits_6_with_the_original_graphql_error(self, capsys):
        fake = _StackGh(
            put=_completed(rc=1, stderr="gh: Forbidden (HTTP 403)"), readback=_OPEN_READBACK
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        message = json.dumps(env)
        assert "part of a stack" in message
        assert "HTTP 403" in message
        assert "GraphQL said" in message
        assert "branch protection policy" not in message

    def test_conflict_409_polls_the_returned_uuid_without_a_second_put(self, capsys):
        fake = _StackGh(
            put=_completed(
                rc=1,
                stdout=_async_body("pending", uuid="in-flight"),
                stderr="gh: Conflict (HTTP 409)",
            ),
        )
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        assert len(fake.puts()) == 1
        assert any("merge-async/in-flight" in part for part in fake.polled()[0])

    def test_conflict_409_without_uuid_exits_6(self, capsys):
        fake = _StackGh(
            put=_completed(rc=1, stdout="{}", stderr="gh: Conflict (HTTP 409)"),
            readback=_OPEN_READBACK,
        )
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert len(fake.puts()) == 1

    def test_failed_status_exits_6_with_the_reason(self, capsys):
        fake = _StackGh(
            polls=[
                _completed(stdout=_async_body("failed", message="Required status check missing"))
            ],
            readback=_OPEN_READBACK,
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert "Required status check missing" in json.dumps(env)

    def test_enqueued_status_is_not_success(self, capsys):
        fake = _StackGh(polls=[_completed(stdout=_async_body("enqueued"))], readback=_OPEN_READBACK)
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert "queued" in json.dumps(env)

    def test_unrecognized_status_exits_3(self, capsys):
        fake = _StackGh(polls=[_completed(stdout=_async_body("weird"))], readback=_OPEN_READBACK)
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert "unrecognized status" in json.dumps(env)

    def test_accept_body_without_status_exits_3(self, capsys):
        fake = _StackGh(put=_completed(stdout="{}"), readback=_OPEN_READBACK)
        code, _ = _run_stack(fake, capsys)
        assert code == 3
        assert fake.polled() == []

    def test_pending_without_uuid_exits_3(self, capsys):
        fake = _StackGh(
            put=_completed(stdout=_async_body("pending", uuid=None)), readback=_OPEN_READBACK
        )
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert "no request UUID" in json.dumps(env)

    def test_top_level_uuid_is_accepted(self, capsys):
        fake = _StackGh(put=_completed(stdout=json.dumps({"status": "pending", "uuid": "top"})))
        code, _ = _run_stack(fake, capsys)
        assert code == 0
        assert any("merge-async/top" in part for part in fake.polled()[0])

    def test_pending_forever_times_out_with_exit_3(self, capsys):
        fake = _StackGh(polls=[_completed(stdout=_async_body("pending"))], readback=_OPEN_READBACK)
        with (
            patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0.05),
            patch.object(_mod, "_ASYNC_POLL_INTERVAL_SECONDS", 0.0),
        ):
            code, env = _run_stack(fake, capsys)
        assert code == 3
        assert env["Error"]["Type"] == "Timeout"
        assert len(fake.polled()) >= 1

    def test_zero_timeout_never_polls(self, capsys):
        fake = _StackGh(readback=_OPEN_READBACK, put=_completed(stdout=_async_body("pending")))
        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, _ = _run_stack(fake, capsys)
        assert code == 3
        assert fake.polled() == []

    def test_timeout_then_merged_readback_is_recovered_success(self, capsys):
        fake = _StackGh(polls=[_completed(stdout=_async_body("pending"))])
        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True

    def test_recovered_success_after_an_async_failure_names_the_script_gate(self, capsys):
        """merge-async runs no branch protection, so the audit must not claim it."""
        fake = _StackGh(polls=[_completed(stdout=_async_body("pending"))])
        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, env = _run_stack(fake, capsys)
        assert code == 0
        approval = env["Data"]["audit"]["approval"]
        assert approval == _mod._APPROVAL_ASYNC
        assert "branch protection" in approval
        assert "evaluates no branch protection" in approval

    def test_recovered_success_runs_the_post_merge_head_check(self, capsys):
        """An async failure that the readback recovers must not skip the head check."""
        fake = _StackGh(
            polls=[_completed(stdout=_async_body("pending"))],
            listings=[
                [_member(40), _member(50)],
                [_member(40), _member(50)],
                [_member(40, "closed", salt=1), _member(50, "closed")],
            ],
        )
        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, env = _run_stack(fake, capsys)
        assert code == 3
        message = json.dumps(env)
        assert "#40" in message
        assert "unreviewed" in message
        assert env["Data"].get("state") != "MERGED"
        assert env["Data"]["audit"]["approval"] == _mod._APPROVAL_ASYNC
        assert env["Data"]["audit"]["result"] == "merged, post-merge check failed"

    def test_recovered_landed_failure_keeps_the_readback_and_the_original_error(self, capsys):
        """A moved head after a recovered merge must not re-read or lose the audit detail.

        Only the first readback succeeds. The audit still needs the merge commit
        (rollback hint) and the async failure that started recovery.
        """
        fake = _StackGh(
            polls=[_completed(stdout=_async_body("pending"))],
            listings=[
                [_member(40), _member(50)],
                [_member(40), _member(50)],
                [_member(40, "closed", salt=1), _member(50, "closed")],
            ],
        )
        readbacks = {"n": 0}

        def one_readback(cmd, **kwargs):
            if _is_readback(cmd):
                readbacks["n"] += 1
                if readbacks["n"] > 1:
                    return _completed(rc=1, stderr="HTTP 502")
            return fake(cmd, **kwargs)

        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, env = _run_stack(one_readback, capsys)
        assert code == 3
        assert readbacks["n"] == 1
        audit = env["Data"]["audit"]
        assert audit["result"] == "merged, post-merge check failed"
        assert audit["rollback"] is not None
        assert "original_error" in audit
        assert "unreviewed" not in audit["original_error"]
        assert "unreviewed" in json.dumps(env)

    def test_recovered_success_with_unchanged_heads_stays_a_success(self, capsys):
        fake = _StackGh(
            polls=[_completed(stdout=_async_body("pending"))],
            listings=[
                [_member(40), _member(50)],
                [_member(40), _member(50)],
                [_member(40, "closed"), _member(50, "closed")],
            ],
        )
        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True

    def test_recovered_success_with_an_unreadable_post_merge_listing_is_not_success(self, capsys):
        fake = _StackGh(
            polls=[_completed(stdout=_async_body("pending"))],
            members=[_member(40), _member(50)],
        )
        original_api = fake._api
        reads = {"stacks": 0}

        def flaky(cmd):
            path = next(part for part in cmd if part.startswith("repos/"))
            if "/stacks/" in path:
                reads["stacks"] += 1
                if reads["stacks"] >= 3:
                    return _completed(rc=1, stderr="HTTP 502")
            return original_api(cmd)

        fake._api = flaky
        with patch.object(_mod, "_ASYNC_POLL_TIMEOUT_SECONDS", 0):
            code, env = _run_stack(fake, capsys)
        assert code == 3
        assert "unverified" in json.dumps(env)

    def test_put_timeout_with_an_empty_pin_set_still_checks_the_landed_heads(self, capsys):
        """The gate passed with no downstack member to pin: pins is {}, not None.

        The recovery still reads the listing once more to compare landed heads.
        """
        fake = _StackGh(put=subprocess.TimeoutExpired(["gh"], 60))
        fake.listings = [[_member(40, "closed"), _member(50)]]
        code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True
        assert len(_stack_reads(fake)) == 3

    def test_gate_failure_then_merged_readback_recovers_without_a_head_check(self, capsys):
        """The gate raised, so nothing was pinned (pins is None): no extra listing read."""
        fake = _StackGh(
            members=[_member(40, "closed", merged=False), _member(50)],
            readback=_MERGED_READBACK,
        )
        code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True
        assert len(_stack_reads(fake)) == 1
        assert fake.puts() == []
        # The gate refused and no request went out: it approved nothing.
        approval = env["Data"]["audit"]["approval"]
        assert approval == _mod._APPROVAL_GATE_REFUSED
        assert approval != _mod._APPROVAL_ASYNC
        assert "refused before any merge request" in approval

    def test_pin_recheck_refusal_then_merged_readback_does_not_claim_the_gate(self, capsys):
        """The pin recheck refused, another actor merged: no head check, no gate approval."""
        fake = _StackGh(
            listings=[
                [_member(40), _member(50)],
                [_member(40, salt=1), _member(50)],
            ],
            readback=_MERGED_READBACK,
        )
        code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True
        assert fake.puts() == []
        assert len(_stack_reads(fake)) == 2
        assert env["Data"]["audit"]["approval"] == _mod._APPROVAL_GATE_REFUSED

    def test_gate_refusal_with_an_open_readback_reports_the_failure_and_no_gate_approval(
        self, capsys
    ):
        fake = _StackGh(
            members=[_member(40, "closed", merged=False), _member(50)],
            readback=_OPEN_READBACK,
        )
        code, env = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []
        audit = env["Data"]["audit"]
        assert audit["approval"] == _mod._APPROVAL_GATE_REFUSED
        assert audit["result"] == "failed"

    def test_refused_request_keeps_the_gate_as_the_approval_when_the_readback_is_merged(
        self, capsys
    ):
        """The gate passed and a request was sent, so the gate is the approval of record."""
        fake = _StackGh(put=_completed(rc=1, stderr="HTTP 422 refused"), readback=_MERGED_READBACK)
        code, env = _run_stack(fake, capsys)
        assert code == 0
        assert len(fake.puts()) == 1
        assert env["Data"]["audit"]["approval"] == _mod._APPROVAL_ASYNC

    def test_one_transient_poll_error_is_tolerated(self, capsys):
        fake = _StackGh(
            polls=[_completed(rc=1, stderr="HTTP 502"), _completed(stdout=_async_body("merged"))]
        )
        code, _ = _run_stack(fake, capsys)
        assert code == 0

    def test_poll_timeout_counts_as_a_poll_error(self, capsys):
        fake = _StackGh(
            polls=[subprocess.TimeoutExpired(["gh"], 30), _completed(stdout=_async_body("merged"))]
        )
        code, _ = _run_stack(fake, capsys)
        assert code == 0

    def test_empty_poll_body_counts_as_a_poll_error(self, capsys):
        fake = _StackGh(polls=[_completed(stdout="{}"), _completed(stdout=_async_body("merged"))])
        code, _ = _run_stack(fake, capsys)
        assert code == 0

    def test_consecutive_poll_errors_exit_3_as_unknown(self, capsys):
        fake = _StackGh(polls=[_completed(rc=1, stderr="HTTP 502")], readback=_OPEN_READBACK)
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert "outcome unknown" in json.dumps(env)
        assert len(fake.polled()) == 3

    def test_put_timeout_then_merged_readback_is_recovered_success(self, capsys):
        fake = _StackGh(put=subprocess.TimeoutExpired(["gh"], 60))
        code, env = _run_stack(fake, capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True

    def test_put_timeout_then_open_readback_exits_3_as_timeout(self, capsys):
        fake = _StackGh(put=subprocess.TimeoutExpired(["gh"], 60), readback=_OPEN_READBACK)
        code, env = _run_stack(fake, capsys)
        assert code == 3
        assert env["Error"]["Type"] == "Timeout"

    def test_merged_status_with_open_readback_is_not_reported_as_success(self, capsys):
        fake = _StackGh(readback=_OPEN_READBACK)
        code, _ = _run_stack(fake, capsys)
        assert code == 3

    def test_auto_does_not_take_the_async_path(self, capsys):
        fake = _StackGh(readback=_OPEN_READBACK)
        code, _ = _run_stack(fake, capsys, ["--auto"])
        assert code == 3
        assert fake.puts() == []
        assert fake.readiness_checked() == []

    def test_head_moved_refusal_never_reaches_the_async_path(self, capsys):
        class _HeadMoved(_StackGh):
            def __call__(self, cmd, **kwargs):
                if list(cmd[:3]) == ["gh", "pr", "merge"]:
                    self.calls.append(list(cmd))
                    return _completed(rc=1, stderr="Head branch was modified. part of a stack")
                return super().__call__(cmd, **kwargs)

        fake = _HeadMoved(readback=_OPEN_READBACK)
        code, _ = _run_stack(fake, capsys)
        assert code == 100
        assert fake.puts() == []


# ---------------------------------------------------------------------------
# Tests: action boundaries (issue #5767, REQ-043)
# ---------------------------------------------------------------------------

_HEAD = "a" * 40
_OTHER_HEAD = "b" * 40


def _pr_state(state: str = "OPEN", head: str = _HEAD) -> str:
    return json.dumps(
        {
            "state": state,
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "headRefName": "feature",
            "headRefOid": head,
        }
    )


class _FakeGh:
    """Route subprocess.run by gh subcommand and record every argv.

    merge: CompletedProcess, or an exception instance to raise.
    readback: stdout string, or None for a failing readback query.
    """

    def __init__(self, *, state=None, merge=None, readback=_MERGED_READBACK):
        self.state = state if state is not None else _pr_state()
        self.merge = merge if merge is not None else _completed(rc=0)
        self.readback = readback
        self.calls: list[list[str]] = []

    def __call__(self, cmd, **kwargs):
        self.calls.append(list(cmd))
        if _is_readback(cmd):
            if self.readback is None:
                return _completed(rc=1, stderr="boom")
            return _completed(stdout=self.readback)
        if list(cmd[:3]) == ["gh", "pr", "view"]:
            return _completed(stdout=self.state)
        if list(cmd[:3]) == ["gh", "pr", "merge"]:
            if isinstance(self.merge, BaseException):
                raise self.merge
            return self.merge
        if list(cmd[:2]) == ["gh", "api"]:
            # REST readback fallback (rate-limit path): strict tests do not
            # script it, so it fails closed like the GraphQL read it follows.
            return _completed(rc=1, stderr="rest fallback unscripted")
        raise AssertionError(f"unexpected command: {cmd!r}")

    def merge_calls(self) -> list[list[str]]:
        return [c for c in self.calls if c[:3] == ["gh", "pr", "merge"]]


def _run_main(fake: _FakeGh, argv: list[str], capsys):
    """Run main() against fake; return (exit_code, envelope)."""
    code = 0
    with (
        patch("merge_pr.assert_gh_authenticated"),
        patch(
            "merge_pr.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
        patch(
            "merge_pr.get_allowed_merge_methods",
            return_value=_ALL_METHODS_ALLOWED,
        ),
        patch("subprocess.run", side_effect=fake),
    ):
        try:
            code = main(["--pull-request", "50", "--strategy", "squash", *argv])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, json.loads(capsys.readouterr().out)


class TestExpectedHeadSha:
    def test_invalid_sha_exits_1_without_any_gh_call(self, capsys):
        fake = _FakeGh()
        code, env = _run_main(fake, ["--expected-head-sha", "not-a-sha"], capsys)
        assert code == 1
        assert env["Error"]["Type"] == "InvalidParams"
        assert fake.calls == []

    def test_short_sha_rejected(self, capsys):
        code, env = _run_main(_FakeGh(), ["--expected-head-sha", "abc123"], capsys)
        assert code == 1
        assert env["Error"]["Type"] == "InvalidParams"

    def test_mismatch_exits_1_and_never_merges(self, capsys):
        fake = _FakeGh(state=_pr_state(head=_OTHER_HEAD))
        code, env = _run_main(fake, ["--expected-head-sha", _HEAD], capsys)
        assert code == 1
        assert env["Error"]["Type"] == "InvalidParams"
        assert _HEAD in env["Error"]["Message"]
        assert _OTHER_HEAD in env["Error"]["Message"]
        assert fake.merge_calls() == []

    def test_missing_head_on_pr_fails_closed(self, capsys):
        state = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            }
        )
        fake = _FakeGh(state=state)
        code, env = _run_main(fake, ["--expected-head-sha", _HEAD], capsys)
        assert code == 1
        assert "unknown" in env["Error"]["Message"]
        assert fake.merge_calls() == []

    def test_match_is_case_insensitive_and_pins_expected_sha(self, capsys):
        fake = _FakeGh()
        code, _ = _run_main(fake, ["--expected-head-sha", _HEAD.upper()], capsys)
        assert code == 0
        merge = fake.merge_calls()[0]
        assert merge[merge.index("--match-head-commit") + 1] == _HEAD.upper()


class TestHeadPinning:
    def test_match_head_commit_uses_fetched_head_by_default(self, capsys):
        fake = _FakeGh()
        code, _ = _run_main(fake, [], capsys)
        assert code == 0
        merge = fake.merge_calls()[0]
        assert merge[merge.index("--match-head-commit") + 1] == _HEAD

    def test_unknown_head_is_refused_without_a_merge_call(self, capsys):
        """No head SHA means nothing to pin, so the merge fails closed."""
        state = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "MERGEABLE",
                "mergeStateStatus": "CLEAN",
            }
        )
        fake = _FakeGh(state=state)
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert fake.merge_calls() == []
        assert env["Data"]["audit"]["result"] == "refused: head SHA unknown"

    @pytest.mark.parametrize(
        "text",
        [
            "Head branch was modified. Review and try the merge again.",
            "the head commit changed",
        ],
    )
    def test_head_moved_refusal_exits_6_without_rest_retry(self, text, capsys):
        fake = _FakeGh(merge=_completed(rc=1, stderr=text), readback=_OPEN_READBACK)
        code, env = _run_main(fake, [], capsys)
        assert code == 100
        assert "head moved" in env["Error"]["Message"]
        assert _HEAD in env["Error"]["Message"]
        assert env["Data"]["audit"]["result"] == "failed"
        assert not any(c[:2] == ["gh", "api"] for c in fake.calls)

    def test_head_moved_error_after_a_landed_merge_is_recovered(self, capsys):
        """gh can report an error after the merge landed; readback decides."""
        fake = _FakeGh(merge=_completed(rc=1, stderr="Head branch was modified"))
        code, env = _run_main(fake, [], capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True


class TestReadback:
    def test_merged_reports_commit_actor_and_rollback(self, capsys):
        fake = _FakeGh()
        code, env = _run_main(fake, [], capsys)
        assert code == 0
        data = env["Data"]
        assert data["action"] == "merged"
        assert data["recovered"] is False
        assert data["readback"]["state"] == "MERGED"
        assert data["readback"]["merge_commit"] == "c0ffee" * 6 + "c0ff"
        assert data["readback"]["merged_by"] == "octocat"
        assert data["audit"]["rollback"] == f"git revert {'c0ffee' * 6 + 'c0ff'}"

    def test_auto_queued_is_pending_and_says_not_merged(self, capsys):
        fake = _FakeGh(readback=_AUTO_READBACK)
        code, env = _run_main(fake, ["--auto"], capsys)
        assert code == 0
        data = env["Data"]
        assert data["state"] == "PENDING"
        assert data["action"] == "auto-merge-enabled"
        assert "NOT merged" in data["message"]
        assert data["audit"]["rollback"] is None
        assert data["audit"]["actor"] == "octocat"

    def test_success_exit_but_open_without_queue_exits_3(self, capsys):
        fake = _FakeGh(readback=_OPEN_READBACK)
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert env["Success"] is False
        assert "readback shows state=OPEN" in env["Error"]["Message"]

    def test_success_exit_but_closed_exits_3(self, capsys):
        fake = _FakeGh(readback=_readback("CLOSED"))
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert "state=CLOSED" in env["Error"]["Message"]

    def test_auto_but_open_without_queue_exits_3(self, capsys):
        fake = _FakeGh(readback=_OPEN_READBACK)
        code, _ = _run_main(fake, ["--auto"], capsys)
        assert code == 3

    @pytest.mark.parametrize("readback", ["not json", "[]"])
    def test_unparseable_readback_exits_3(self, readback, capsys):
        code, env = _run_main(_FakeGh(readback=readback), [], capsys)
        assert code == 3
        assert "unverified" in env["Error"]["Message"]

    def test_readback_query_failure_exits_3_never_success(self, capsys):
        code, env = _run_main(_FakeGh(readback=None), [], capsys)
        assert code == 3
        assert env["Success"] is False
        assert env["Error"]["Type"] == "ApiError"

    def test_readback_timeout_exits_3(self, capsys):
        base = _FakeGh()

        def _side(cmd, **kwargs):
            if _is_readback(cmd):
                raise subprocess.TimeoutExpired(cmd, 30)
            return base(cmd, **kwargs)

        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch(
                "merge_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch("subprocess.run", side_effect=_side),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "50", "--strategy", "squash"])
        assert exc.value.code == 3
        assert json.loads(capsys.readouterr().out)["Success"] is False


class TestPartialFailureRecovery:
    def test_merge_fails_but_readback_merged_is_recovered_success(self, capsys):
        fake = _FakeGh(merge=_completed(rc=1, stderr="network reset"))
        code, env = _run_main(fake, [], capsys)
        assert code == 0
        data = env["Data"]
        assert data["action"] == "merged"
        assert data["recovered"] is True
        assert "network reset" in data["audit"]["original_error"]

    def test_merge_fails_and_readback_open_reports_original_error(self, capsys):
        fake = _FakeGh(
            merge=_completed(rc=1, stderr="network reset"),
            readback=_OPEN_READBACK,
        )
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert "network reset" in env["Error"]["Message"]
        assert env["Data"]["audit"]["result"] == "failed"

    def test_merge_fails_and_readback_fails_reports_original_error(self, capsys):
        fake = _FakeGh(merge=_completed(rc=1, stderr="network reset"), readback=None)
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert "unverified" in env["Error"]["Message"]
        assert "unverified" in env["Data"]["audit"]["result"]

    def test_timeout_then_merged_is_recovered_success(self, capsys):
        fake = _FakeGh(merge=subprocess.TimeoutExpired(["gh"], 60))
        code, env = _run_main(fake, [], capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True
        assert "timed out" in env["Data"]["audit"]["original_error"]

    def test_timeout_then_open_exits_3(self, capsys):
        fake = _FakeGh(
            merge=subprocess.TimeoutExpired(["gh"], 60),
            readback=_OPEN_READBACK,
        )
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert env["Error"]["Type"] == "Timeout"
        assert "outcome unknown" in env["Error"]["Message"]

    def test_conflict_failure_reads_back_and_exits_6_when_open(self, capsys):
        fake = _FakeGh(merge=_completed(rc=1, stderr="not mergeable"), readback=_OPEN_READBACK)
        code, env = _run_main(fake, [], capsys)
        assert code == 100
        assert any(_is_readback(c) for c in fake.calls)
        assert env["Data"]["audit"]["result"] == "failed"

    def test_auto_failure_with_armed_request_is_queued(self, capsys):
        """An armed auto-merge request after an error is queued, not failed."""
        fake = _FakeGh(merge=_completed(rc=1, stderr="network reset"), readback=_AUTO_READBACK)
        code, env = _run_main(fake, ["--auto"], capsys)
        assert code == 0
        assert env["Data"]["action"] == "auto-merge-enabled"
        assert env["Data"]["recovered"] is True

    def test_merged_readback_with_a_different_head_is_unverified(self, capsys):
        other = json.loads(_MERGED_READBACK) | {"headRefOid": _OTHER_HEAD}
        fake = _FakeGh(readback=json.dumps(other))
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert "does not match the pinned head" in env["Error"]["Message"]

    def test_merged_readback_with_no_head_is_unverified(self, capsys):
        missing = json.loads(_MERGED_READBACK) | {"headRefOid": None}
        code, _ = _run_main(_FakeGh(readback=json.dumps(missing)), [], capsys)
        assert code == 3


class TestRetryDuplication:
    def test_already_merged_makes_no_merge_call(self, capsys):
        fake = _FakeGh(state=_pr_state("MERGED"))
        code, env = _run_main(fake, [], capsys)
        assert code == 0
        assert env["Data"]["action"] == "none"
        assert fake.merge_calls() == []
        assert not any(c[:2] == ["gh", "api"] for c in fake.calls)

    def test_already_merged_with_wrong_expected_sha_is_refused(self, capsys):
        fake = _FakeGh(state=_pr_state("MERGED", head=_OTHER_HEAD))
        code, _ = _run_main(fake, ["--expected-head-sha", _HEAD], capsys)
        assert code == 1
        assert fake.merge_calls() == []


class TestAuditRecord:
    def test_success_audit_has_required_fields(self, capsys):
        _, env = _run_main(_FakeGh(), [], capsys)
        audit = env["Data"]["audit"]
        assert set(audit) >= {
            "actor",
            "target",
            "action",
            "approval",
            "result",
            "rollback",
            "residual_risk",
        }
        assert audit["actor"] == "octocat"
        assert audit["target"] == {"repo": "o/r", "pull_request": 50, "head_sha": _HEAD}
        assert audit["approval"] == "repository branch protection (server-enforced)"
        assert audit["result"] == "merged"
        assert audit["residual_risk"]
        assert "original_error" not in audit

    def test_sync_rest_fallback_keeps_the_branch_protection_approval(self, capsys):
        fake = _BlockedThenRest(rest=_completed(stdout=json.dumps({"merged": True})))
        _, env = _run_main(fake, [], capsys)
        assert env["Data"]["audit"]["approval"] == _mod._APPROVAL

    def test_async_stack_merge_records_the_script_gate_as_approval(self, capsys):
        _, env = _run_stack(_StackGh(), capsys)
        assert env["Data"]["audit"]["approval"] == _mod._APPROVAL_ASYNC
        assert env["Data"]["audit"]["approval"] != _mod._APPROVAL

    def test_error_envelope_carries_audit(self, capsys):
        _, env = _run_main(_FakeGh(readback=_OPEN_READBACK), [], capsys)
        assert env["Data"]["audit"]["target"]["head_sha"] == _HEAD
        assert env["Data"]["audit"]["actor"] is None
        assert env["Data"]["audit"]["rollback"] is None


class _BlockedThenRest(_FakeGh):
    """GraphQL merge refuses as BLOCKED; the REST PUT behaves as configured."""

    def __init__(self, *, rest, **kwargs):
        super().__init__(merge=_completed(rc=1, stderr="Pull request is BLOCKED"), **kwargs)
        self.rest = rest

    def __call__(self, cmd, **kwargs):
        if list(cmd[:4]) == ["gh", "api", "-X", "PUT"]:
            self.calls.append(list(cmd))
            if isinstance(self.rest, BaseException):
                raise self.rest
            return self.rest
        return super().__call__(cmd, **kwargs)


class TestRestPathTimeouts:
    """Issue #5767 review: a hung REST PUT must reach the readback, not a traceback."""

    def test_rest_timeout_then_merged_is_recovered_success(self, capsys):
        fake = _BlockedThenRest(rest=subprocess.TimeoutExpired(["gh"], 60))
        code, env = _run_main(fake, [], capsys)
        assert code == 0
        assert env["Data"]["recovered"] is True
        assert "REST merge" in env["Data"]["audit"]["original_error"]

    def test_rest_timeout_then_open_exits_3_as_timeout(self, capsys):
        fake = _BlockedThenRest(
            rest=subprocess.TimeoutExpired(["gh"], 60),
            readback=_OPEN_READBACK,
        )
        code, env = _run_main(fake, [], capsys)
        assert code == 3
        assert env["Error"]["Type"] == "Timeout"

    def test_pr_is_merged_returns_false_on_timeout(self):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(["gh"], 60)):
            assert _mod._pr_is_merged(50, "o/r") is False


class TestRollbackHint:
    """The audit rollback hint must be a command that works for the strategy."""

    _SHA = "c0ffee" * 6 + "c0ff"

    def test_merge_commit_needs_mainline_parent(self):
        assert _mod._rollback_hint("merge", self._SHA) == f"git revert -m 1 {self._SHA}"

    def test_squash_reverts_the_single_commit(self):
        assert _mod._rollback_hint("squash", self._SHA) == f"git revert {self._SHA}"

    def test_rebase_names_every_landed_commit(self):
        hint = _mod._rollback_hint("rebase", self._SHA)
        assert hint is not None
        assert "each commit" in hint

    def test_no_merge_commit_gives_no_hint(self):
        assert _mod._rollback_hint("squash", None) is None


class TestRefusalAudit:
    def test_closed_refusal_carries_audit(self, capsys):
        code, env = _run_main(_FakeGh(state=_pr_state("CLOSED")), [], capsys)
        assert code == 100
        assert env["Data"]["audit"]["result"] == "refused: PR is closed"

    def test_head_mismatch_refusal_carries_audit(self, capsys):
        fake = _FakeGh(state=_pr_state(head=_OTHER_HEAD))
        code, env = _run_main(fake, ["--expected-head-sha", _HEAD], capsys)
        assert code == 1
        assert env["Data"]["audit"]["action"] == "none"
        assert _OTHER_HEAD in env["Data"]["audit"]["result"]

    def test_already_merged_carries_audit(self, capsys):
        _, env = _run_main(_FakeGh(state=_pr_state("MERGED")), [], capsys)
        assert env["Data"]["audit"]["result"] == "already merged; no merge call"


_LEAKED_TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"

_REFUSALS = [
    pytest.param("Head branch was modified", "head moved", id="head-moved"),
    pytest.param(
        "Pull request is not mergeable: conflicts", "is not mergeable", id="not-mergeable"
    ),
    pytest.param("Pull request is BLOCKED by a rule", "branch protection", id="blocked"),
]


def _refused(stderr: str):
    """A fake gh whose merge fails with ``stderr``; REST also fails for the BLOCKED path."""
    fake = _BlockedThenRest(rest=_completed(rc=1, stderr="rest denied"), readback=_OPEN_READBACK)
    fake.merge = _completed(rc=1, stderr=stderr)
    return fake


class TestRefusalMessagesAreSanitized:
    """The three refusal messages built from raw gh output redact and collapse it (#6506)."""

    @pytest.mark.parametrize(("stderr", "marker"), _REFUSALS)
    def test_token_in_gh_output_is_redacted(self, stderr, marker, capsys):
        fake = _refused(f"{stderr}\n\ttoken {_LEAKED_TOKEN}\nnext line")
        code, env = _run_main(fake, [], capsys)
        message = env["Error"]["Message"]
        assert code != 0
        assert marker in message
        assert _LEAKED_TOKEN not in message
        assert "[REDACTED]" in message

    @pytest.mark.parametrize(("stderr", "marker"), _REFUSALS)
    def test_control_whitespace_in_gh_output_is_collapsed(self, stderr, marker, capsys):
        fake = _refused(f"{stderr}\nforged log line\r\nanother")
        _, env = _run_main(fake, [], capsys)
        message = env["Error"]["Message"]
        assert marker in message
        assert "forged log line another" in message
        assert "\r" not in message

    @pytest.mark.parametrize(("stderr", "marker"), _REFUSALS)
    def test_long_gh_output_is_bounded(self, stderr, marker, capsys):
        fake = _refused(stderr + " " + "x" * 5000)
        _, env = _run_main(fake, [], capsys)
        assert len(env["Error"]["Message"]) < 500


class TestDryRun:
    """--dry-run stops after the pre-merge refusals and before any merge call (ADR-112)."""

    def test_open_pr_reports_would_merge_with_a_no_merge_audit(self, capsys):
        fake = _FakeGh()
        code, env = _run_main(fake, ["--dry-run"], capsys)

        data = env["Data"]
        assert code == 0
        assert data["action"] == "would_merge"
        assert data["dryRun"] is True
        assert data["head_sha"] == _HEAD
        assert data["audit"]["action"] == "none"
        assert data["audit"]["result"] == "dry run; no merge call"
        assert data["audit"]["rollback"] is None
        assert fake.merge_calls() == []
        assert not any(c[:2] == ["gh", "api"] for c in fake.calls)

    def test_already_merged_pr_reports_the_real_noop_action_with_the_marker(self, capsys):
        fake = _FakeGh(state=_pr_state(state="MERGED"))
        code, env = _run_main(fake, ["--dry-run"], capsys)

        assert code == 0
        assert env["Data"]["action"] == "none"
        assert env["Data"]["dryRun"] is True
        assert fake.merge_calls() == []

    def test_already_merged_pr_without_dry_run_has_no_marker(self, capsys):
        fake = _FakeGh(state=_pr_state(state="MERGED"))
        code, env = _run_main(fake, [], capsys)

        assert code == 0
        assert env["Data"]["action"] == "none"
        assert "dryRun" not in env["Data"]

    def test_closed_pr_still_fails_with_the_same_exit_code(self, capsys):
        fake = _FakeGh(state=_pr_state(state="CLOSED"))
        code, env = _run_main(fake, ["--dry-run"], capsys)

        assert code == 100
        assert env["Data"]["audit"]["result"] == "refused: PR is closed"
        assert fake.merge_calls() == []

    def test_head_pin_mismatch_still_fails(self, capsys):
        fake = _FakeGh(state=_pr_state(head=_OTHER_HEAD))
        code, env = _run_main(fake, ["--dry-run", "--expected-head-sha", _HEAD], capsys)

        assert code == 1
        assert env["Error"]["Type"] == "InvalidParams"

    def test_unknown_head_still_fails_closed(self, capsys):
        state = json.dumps({"state": "OPEN", "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN"})
        code, env = _run_main(_FakeGh(state=state), ["--dry-run"], capsys)

        assert code == 3
        assert env["Data"]["audit"]["result"] == "refused: head SHA unknown"

    def test_unknown_mergeability_still_rejected_on_a_direct_merge(self, capsys):
        state = json.dumps(
            {
                "state": "OPEN",
                "mergeable": "UNKNOWN",
                "mergeStateStatus": "UNKNOWN",
                "headRefOid": _HEAD,
            }
        )
        fake = _FakeGh(state=state)
        code, _ = _run_main(fake, ["--dry-run"], capsys)

        assert code != 0
        assert fake.merge_calls() == []

    def test_default_run_has_no_dry_run_key(self, capsys):
        code, env = _run_main(_FakeGh(), [], capsys)

        assert code == 0
        assert "dryRun" not in env["Data"]


class TestRestRetryOnRateLimit:
    """GraphQL rate-limit failure triggers the REST fallback (2026-11 fleet incident).

    GraphQL and REST core rate limits are separate budgets, so an exhausted
    GraphQL budget does not block the REST merge endpoint.
    """

    _STATE = json.dumps(
        {
            "state": "OPEN",
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "headRefName": "feature",
            "headRefOid": _FIXTURE_HEAD,
        }
    )

    def _make_side_effect(
        self,
        graphql_fail_stderr: str,
        rest_rc: int,
        rest_stdout: str = "",
        readback: str = _MERGED_READBACK,
    ):
        calls = []

        def _side(cmd, **kwargs):
            calls.append(cmd)
            if len(calls) == 1:
                return _completed(stdout=self._STATE, rc=0)
            if len(calls) == 2:
                return _completed(rc=1, stderr=graphql_fail_stderr)
            if len(calls) == 3:
                return _completed(rc=rest_rc, stdout=rest_stdout)
            return _completed(stdout=readback, rc=0)

        return _side, calls

    def _run(self, side, argv=None):
        argv = argv or ["--pull-request", "50", "--strategy", "squash"]
        with (
            patch("merge_pr.assert_gh_authenticated"),
            patch("merge_pr.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch("merge_pr.get_allowed_merge_methods", return_value=_ALL_METHODS_ALLOWED),
            patch("subprocess.run", side_effect=side),
        ):
            return main(argv)

    def test_rate_limit_retries_rest_and_succeeds(self, capsys):
        rest_body = json.dumps({"merged": True, "sha": _FIXTURE_HEAD})
        side, calls = self._make_side_effect(
            "API rate limit exceeded for user ID 123",
            rest_rc=0,
            rest_stdout=rest_body,
        )
        rc = self._run(side)
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["Data"]["state"] == "MERGED"
        assert len(calls) == 4

    def test_rate_limit_case_insensitive_match(self, capsys):
        rest_body = json.dumps({"merged": True, "sha": _FIXTURE_HEAD})
        side, calls = self._make_side_effect(
            "graphql: RATE LIMIT exhausted",
            rest_rc=0,
            rest_stdout=rest_body,
        )
        rc = self._run(side)
        assert rc == 0
        assert len(calls) == 4

    def test_rate_limit_rest_also_fails_reports_rate_limit_error(self, capsys):
        side, calls = self._make_side_effect(
            "API rate limit exceeded",
            rest_rc=1,
            rest_stdout="",
            readback=_OPEN_READBACK,
        )
        with pytest.raises(SystemExit):
            self._run(side)
        assert len(calls) >= 3

    def test_auto_does_not_retry_on_rate_limit(self):
        side, calls = self._make_side_effect(
            "API rate limit exceeded",
            rest_rc=0,
            rest_stdout=json.dumps({"merged": True, "sha": _FIXTURE_HEAD}),
        )
        with pytest.raises(SystemExit):
            self._run(side, argv=["--pull-request", "50", "--auto"])
        # No REST retry: no `gh api` merge call appears.
        assert not any(list(c[:2]) == ["gh", "api"] for c in calls)
