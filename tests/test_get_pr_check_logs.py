"""Tests for get_pr_check_logs.py skill script."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(".claude/skills/github/scripts/pr/get_pr_check_logs.py")
main = _mod.main
build_parser = _mod.build_parser
get_run_id_from_url = _mod.get_run_id_from_url
get_job_id_from_url = _mod.get_job_id_from_url
is_github_actions_url = _mod.is_github_actions_url
get_failure_snippets = _mod.get_failure_snippets
_is_failing = _mod._is_failing
get_failed_steps = _mod.get_failed_steps
get_check_logs = _mod.get_check_logs


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


def _pr3076_shaped_log() -> list[str]:
    """Synthesize the PR #3076 Reliability Review log shape (issue #3113).

    Early echoed workflow source and an action input match failure words near
    the top; the authoritative verdict, exit code, and process-exit marker
    appear far down a 1180+ line log. Reproduces the budget-exhaustion bug.
    """
    lines = [f"setup step {i}" for i in range(150)]
    lines.append('echo "::error::Invalid agent name: $AGENT"')
    lines += [f"config line {i}" for i in range(59)]
    lines.append("fail-on-cache-miss: false")
    lines += [f"more config {i}" for i in range(30)]
    lines.append('echo "::error::copilot command not found after installation"')
    lines += [f"progress {i}" for i in range(len(lines), 662)]
    lines.append("Verdict: CRITICAL_FAIL")
    lines.append("Review detail line")
    lines.append("Exit Code: 1")
    lines += [f"teardown {i}" for i in range(len(lines), 1181)]
    lines.append("##[error]Process completed with exit code 1")
    return lines


# ---------------------------------------------------------------------------
# Tests: URL parsing
# ---------------------------------------------------------------------------


class TestUrlParsing:
    def test_get_run_id(self):
        url = "https://github.com/org/repo/actions/runs/12345678/job/9999"
        assert get_run_id_from_url(url) == "12345678"

    def test_get_run_id_no_match(self):
        assert get_run_id_from_url("https://example.com") is None

    def test_get_job_id(self):
        url = "https://github.com/org/repo/actions/runs/123/job/456"
        assert get_job_id_from_url(url) == "456"

    def test_get_job_id_no_match(self):
        assert get_job_id_from_url("https://example.com") is None

    def test_is_github_actions_url_true(self):
        assert is_github_actions_url("https://github.com/org/repo/actions/runs/123")

    def test_is_github_actions_url_false(self):
        assert not is_github_actions_url("https://circleci.com/build/123")

    def test_is_github_actions_url_empty(self):
        assert not is_github_actions_url("")


# ---------------------------------------------------------------------------
# Tests: get_failure_snippets
# ---------------------------------------------------------------------------


class TestGetFailureSnippets:
    def test_finds_error_lines(self):
        lines = [
            "Step 1: Setup",
            "Downloading...",
            "ERROR: Build failed",
            "See logs for details",
            "Step 2: Cleanup",
        ]
        snippets = get_failure_snippets(lines, context_lines=1, max_lines=100)
        assert len(snippets) >= 1
        assert "ERROR" in snippets[0]["MatchedLine"]

    def test_empty_log(self):
        assert get_failure_snippets([], context_lines=1, max_lines=100) == []

    def test_max_lines_limit(self):
        lines = [f"ERROR: failure {i}" for i in range(50)]
        snippets = get_failure_snippets(lines, context_lines=0, max_lines=5)
        total_extracted = sum(len(s["Context"].splitlines()) for s in snippets)
        assert total_extracted <= 5

    def test_context_lines(self):
        lines = [
            "before1",
            "before2",
            "ERROR: something failed",
            "after1",
            "after2",
        ]
        snippets = get_failure_snippets(lines, context_lines=2, max_lines=100)
        assert len(snippets) == 1
        assert "before1" in snippets[0]["Context"]
        assert "after2" in snippets[0]["Context"]

    def test_late_verdict_survives_early_echoed_source(self):
        # Regression for #3113 (PR #3076 shape): echoed workflow source and an
        # action input near the top match failure words; the real verdict and
        # exit code sit ~660 lines down a 1180+ line log. The bounded snippet
        # must still surface the verdict and exit code, not the echoed source.
        lines = _pr3076_shaped_log()
        snippets = get_failure_snippets(lines, context_lines=30, max_lines=160)
        combined = "\n".join(s["Context"] for s in snippets)
        assert "Verdict: CRITICAL_FAIL" in combined
        assert "Exit Code: 1" in combined

    def test_authoritative_verdict_is_root_not_echoed_source(self):
        # Criterion: `fail-on-cache-miss: false` and echoed `echo "::error::"`
        # must not be the primary (root) snippet when a real verdict exists.
        lines = _pr3076_shaped_log()
        snippets = get_failure_snippets(lines, context_lines=30, max_lines=160)
        assert _mod._AUTHORITATIVE_PATTERN.search(snippets[0]["MatchedLine"])
        assert "fail-on-cache-miss" not in snippets[0]["Context"]

    def test_budget_respected_with_late_verdict(self):
        lines = _pr3076_shaped_log()
        snippets = get_failure_snippets(lines, context_lines=30, max_lines=160)
        total = sum(len(s["Context"].splitlines()) for s in snippets)
        assert total <= 160

    def test_late_failure_survives_many_early_matches(self):
        # Criterion: a real failure in the final quarter stays visible when
        # setup text holds more than three earlier failure-pattern matches.
        lines = [f"error in setup step {i}" for i in range(20)]
        lines += [f"progress {i}" for i in range(300)]
        lines.append("error: the real late failure")
        lines += [f"teardown {i}" for i in range(10)]
        snippets = get_failure_snippets(lines, context_lines=5, max_lines=40)
        combined = "\n".join(s["Context"] for s in snippets)
        assert "the real late failure" in combined

    def test_overlapping_windows_are_merged(self):
        # Criterion: overlapping selected windows are merged/deduplicated.
        lines = ["ok line"] * 12
        lines[4] = "error one"
        lines[6] = "error two"
        snippets = get_failure_snippets(lines, context_lines=3, max_lines=100)
        assert len(snippets) == 1
        assert "error one" in snippets[0]["Context"]
        assert "error two" in snippets[0]["Context"]


# ---------------------------------------------------------------------------
# Tests: build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_defaults(self):
        args = build_parser().parse_args([])
        assert args.pull_request == 0
        assert args.max_lines == 160
        assert args.context_lines == 30
        assert args.check_name == []

    def test_check_name_is_repeatable(self):
        args = build_parser().parse_args(["--check-name", "a", "--check-name", "b"])
        assert args.check_name == ["a", "b"]


class TestIsFailing:
    def test_rejects_non_dict_check(self):
        with pytest.raises(TypeError, match="check must be a dict"):
            _is_failing("not-a-check")


# ---------------------------------------------------------------------------
# Tests: main
# ---------------------------------------------------------------------------


class TestMain:
    def test_not_authenticated_exits_4(self):
        with patch(
            "get_pr_check_logs.assert_gh_authenticated",
            side_effect=SystemExit(4),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pull-request", "1"])
            assert exc.value.code == 4

    def test_no_pr_or_input_returns_1(self, capsys):
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main([])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False

    def test_pipeline_mode_no_failures(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Number": 42,
                "Checks": [
                    {"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""},
                ],
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 0

    def test_pipeline_mode_merge_ref_unusable_returns_1(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {
                    "Number": 42,
                    "MergeRefUsable": False,
                    "MergeStateWarning": "merge ref is conflicting",
                    "Checks": [
                        {"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""},
                    ],
                },
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert output["Error"]["Message"] == "merge ref is conflicting"

    def test_standalone_merge_ref_unusable_returns_1(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {
                    "Number": 42,
                    "MergeRefUsable": False,
                    "MergeStateWarning": "merge ref is conflicting",
                    "Checks": [
                        {"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""},
                    ],
                },
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_check_logs.subprocess.run",
                return_value=_completed(stdout=checks_json, rc=1),
            ) as run_mock,
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert output["Error"]["Message"] == "merge ref is conflicting"
        assert run_mock.call_args.kwargs["encoding"] == "utf-8"
        assert run_mock.call_args.kwargs["errors"] == "replace"

    def test_pipeline_mode_enveloped_payload_finds_failures(self, capsys):
        """Regression for #2256: pipeline mode must unwrap the Data envelope."""
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {
                    "Number": 2240,
                    "Checks": [
                        {
                            "Name": "Validate Spec Coverage",
                            "Conclusion": "FAILURE",
                            "IsRequired": True,
                            "DetailsUrl": "https://circleci.com/build/123",
                        },
                        {
                            "Name": "build",
                            "Conclusion": "SUCCESS",
                            "IsRequired": True,
                            "DetailsUrl": "",
                        },
                    ],
                    "FailedCount": 1,
                    "HasChecks": True,
                },
                "Error": None,
                "Metadata": {},
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 1
        assert output["Data"]["PullRequest"] == 2240

    def test_pipeline_mode_null_data_fails_loud(self, capsys):
        checks_json = json.dumps({"Success": True, "Data": None, "Error": None})
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert "malformed Data payload" in output["Error"]["Message"]

    def test_pipeline_mode_null_checks_returns_no_failures(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {"Number": 2240, "Checks": None},
                "Error": None,
                "Metadata": {},
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 0
        assert output["Data"]["PullRequest"] == 2240

    def test_pipeline_mode_malformed_checks_fails_loud(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {"Number": 2240, "Checks": "not-a-list"},
                "Error": None,
                "Metadata": {},
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert "malformed Checks payload" in output["Error"]["Message"]

    def test_pipeline_mode_malformed_check_item_fails_loud(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {"Number": 2240, "Checks": ["not-a-check"]},
                "Error": None,
                "Metadata": {},
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert "malformed Checks payload" in output["Error"]["Message"]

    def test_pipeline_mode_external_ci(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Number": 42,
                "Checks": [
                    {
                        "Name": "external",
                        "Conclusion": "FAILURE",
                        "DetailsUrl": "https://circleci.com/build/123",
                    },
                ],
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["CheckLogs"][0]["LogSource"] == "external"

    def test_status_context_error_is_failing_via_flag(self, capsys):
        # Regression for #2291: a StatusContext in ERROR state carries
        # IsFailing=True and Conclusion="ERROR". It must be treated as failing,
        # not reported as "no failing checks".
        checks_json = json.dumps(
            {
                "Success": True,
                "Number": 42,
                "Checks": [
                    {
                        "Name": "Validate PR",
                        "Type": "StatusContext",
                        "Conclusion": "ERROR",
                        "IsFailing": True,
                        "DetailsUrl": "https://example.com/status/1",
                    },
                ],
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 1

    def test_error_conclusion_is_failing_via_fallback(self, capsys):
        # Regression for #2291: when a check lacks the producer-computed
        # IsFailing flag, Conclusion="ERROR" must still count as failing.
        checks_json = json.dumps(
            {
                "Success": True,
                "Number": 42,
                "Checks": [
                    {
                        "Name": "Validate PR",
                        "Conclusion": "ERROR",
                        "DetailsUrl": "https://example.com/status/1",
                    },
                ],
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 1

    def test_check_run_failing_conclusions_use_fallback(self, capsys):
        checks_json = json.dumps(
            {
                "Success": True,
                "Number": 42,
                "Checks": [
                    {
                        "Name": "Validate PR",
                        "Conclusion": "STALE",
                        "DetailsUrl": "https://example.com/status/1",
                    },
                    {
                        "Name": "Build",
                        "Conclusion": "STARTUP_FAILURE",
                        "DetailsUrl": "https://example.com/status/2",
                    },
                ],
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 2

    def test_passing_status_context_not_failing(self, capsys):
        # IsFailing=False must be honored even though dict.get default differs.
        checks_json = json.dumps(
            {
                "Success": True,
                "Number": 42,
                "Checks": [
                    {
                        "Name": "Validate PR",
                        "Type": "StatusContext",
                        "Conclusion": "SUCCESS",
                        "IsFailing": False,
                        "DetailsUrl": "",
                    },
                ],
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 0


# ---------------------------------------------------------------------------
# Tests: merge ref unusable + failing checks (issue #3911)
# ---------------------------------------------------------------------------


class TestMergeRefUnusableWithFailingChecks:
    """When merge ref is unusable, continue to fetch logs for failing checks (issue #3911)."""

    def _failing_check_payload(self, details_url: str = "https://circleci.com/build/999") -> str:
        return json.dumps(
            {
                "Success": True,
                "Data": {
                    "Number": 3771,
                    "MergeRefUsable": False,
                    "MergeStateWarning": (
                        "PR merge ref cannot be built because GitHub reports merge conflicts"
                    ),
                    "Checks": [
                        {
                            "Name": "Validate PR",
                            "Conclusion": "FAILURE",
                            "IsFailing": True,
                            "DetailsUrl": details_url,
                            "Status": "COMPLETED",
                        },
                    ],
                },
            }
        )

    def test_pipeline_unusable_ref_with_no_failing_checks_exits_1(self, capsys):
        """No failing checks + unusable merge ref -> exit 1 (incomplete check set)."""
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {
                    "Number": 42,
                    "MergeRefUsable": False,
                    "MergeStateWarning": "merge ref is conflicting",
                    "Checks": [
                        {"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""},
                    ],
                },
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        # Still exits 1: merge ref unusable AND no failing checks visible
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False

    def test_pipeline_unusable_ref_with_external_failing_check_exits_zero(self, capsys):
        """Failing check with non-Actions URL + unusable merge ref -> fetch attempted, exit 0."""
        checks_json = self._failing_check_payload("https://circleci.com/build/999")
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        # Exit 0: we emitted a warning and processed the failing check list
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is True
        assert output["Data"]["FailingChecks"] == 1

    def test_pipeline_unusable_ref_with_failing_check_without_details_exits_1(self, capsys):
        """Failing check without DetailsUrl + unusable merge ref -> no logs available."""
        checks_json = self._failing_check_payload("")
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            rc = main(["--checks-input", checks_json])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False

    def test_pipeline_unusable_ref_emits_warning_to_stderr(self, capsys):
        """Warning message appears on stderr when merge ref is unusable."""
        checks_json = self._failing_check_payload()
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
        ):
            main(["--checks-input", checks_json])
        _, err = capsys.readouterr()
        assert "[WARNING]" in err

    def test_standalone_unusable_ref_with_no_failing_checks_exits_1(self, capsys):
        """Standalone mode: unusable ref + no failing checks -> exit 1."""
        checks_json = json.dumps(
            {
                "Success": True,
                "Data": {
                    "Number": 42,
                    "MergeRefUsable": False,
                    "MergeStateWarning": "merge ref is conflicting",
                    "Checks": [
                        {"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""},
                    ],
                },
            }
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_check_logs.subprocess.run",
                return_value=_completed(stdout=checks_json, rc=0),
            ),
        ):
            rc = main(["--pull-request", "42"])
        assert rc == 1

    def test_standalone_unusable_ref_with_failing_check_continues(self, capsys):
        """Standalone mode: unusable ref + failing check -> continue, emit warning."""
        checks_json = self._failing_check_payload()
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_check_logs.subprocess.run",
                return_value=_completed(stdout=checks_json, rc=0),
            ),
        ):
            rc = main(["--pull-request", "3771"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["Data"]["FailingChecks"] == 1


# ---------------------------------------------------------------------------
# Tests: --check-name filter and failing step names (defect D8)
# ---------------------------------------------------------------------------

_GHA_URL = "https://github.com/o/r/actions/runs/111/job/222"


def _two_failing_checks_json() -> str:
    return json.dumps(
        {
            "Success": True,
            "Number": 7,
            "Checks": [
                {
                    "Name": "Enforce Blocking Issues",
                    "Conclusion": "FAILURE",
                    "DetailsUrl": "https://circleci.com/build/1",
                },
                {
                    "Name": "Validate PR title",
                    "Conclusion": "FAILURE",
                    "DetailsUrl": "https://circleci.com/build/2",
                },
                {"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""},
            ],
        }
    )


def _run_main(args: list[str]) -> int:
    with (
        patch("get_pr_check_logs.assert_gh_authenticated"),
        patch(
            "get_pr_check_logs.resolve_repo_params",
            return_value=RepoInfo(owner="o", repo="r"),
        ),
    ):
        return main(args)


class TestCheckNameFilter:
    def test_filter_keeps_only_the_named_failing_check(self, capsys):
        rc = _run_main(
            ["--checks-input", _two_failing_checks_json(), "--check-name", "Validate PR title"]
        )
        assert rc == 0
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["FailingChecks"] == 1
        assert [c["Name"] for c in data["CheckLogs"]] == ["Validate PR title"]
        assert data["CheckNames"] == ["Validate PR title"]

    def test_without_filter_all_failing_checks_are_reported(self, capsys):
        rc = _run_main(["--checks-input", _two_failing_checks_json()])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["FailingChecks"] == 2
        assert data["CheckNames"] == []

    def test_filter_is_case_insensitive(self, capsys):
        rc = _run_main(
            [
                "--checks-input",
                _two_failing_checks_json(),
                "--check-name",
                "enforce BLOCKING issues",
            ]
        )
        assert rc == 0
        data = json.loads(capsys.readouterr().out)["Data"]
        assert [c["Name"] for c in data["CheckLogs"]] == ["Enforce Blocking Issues"]

    def test_filter_accepts_several_names(self, capsys):
        rc = _run_main(
            [
                "--checks-input",
                _two_failing_checks_json(),
                "--check-name",
                "Enforce Blocking Issues",
                "--check-name",
                "Validate PR title",
            ]
        )
        assert rc == 0
        assert json.loads(capsys.readouterr().out)["Data"]["FailingChecks"] == 2

    def test_unknown_name_fails_and_lists_available_checks(self, capsys):
        rc = _run_main(["--checks-input", _two_failing_checks_json(), "--check-name", "nope"])
        assert rc == 1
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        message = output["Error"]["Message"]
        assert "nope" in message
        assert "Enforce Blocking Issues" in message
        assert "build" in message

    def test_one_unknown_name_among_known_names_fails(self, capsys):
        rc = _run_main(
            [
                "--checks-input",
                _two_failing_checks_json(),
                "--check-name",
                "build",
                "--check-name",
                "missing",
            ]
        )
        assert rc == 1
        assert "missing" in json.loads(capsys.readouterr().out)["Error"]["Message"]

    def test_passing_named_check_reports_no_failing_checks(self, capsys):
        rc = _run_main(["--checks-input", _two_failing_checks_json(), "--check-name", "build"])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["FailingChecks"] == 0
        assert data["CheckLogs"] == []
        assert data["CheckNames"] == ["build"]

    def test_passing_named_check_summary_names_the_filter(self, capsys):
        rc = _run_main(
            [
                "--checks-input",
                _two_failing_checks_json(),
                "--check-name",
                "build",
                "--output-format",
                "human",
            ]
        )
        assert rc == 0
        out = capsys.readouterr().out
        assert "build" in out
        assert "No failing checks to analyze" not in out

    def test_no_filter_no_failing_keeps_generic_summary(self, capsys):
        passing = json.dumps(
            {
                "Success": True,
                "Number": 7,
                "Checks": [{"Name": "build", "Conclusion": "SUCCESS", "DetailsUrl": ""}],
            }
        )
        rc = _run_main(["--checks-input", passing])
        assert rc == 0
        data = json.loads(capsys.readouterr().out)["Data"]
        assert data["CheckNames"] == []


def _job_json(steps: list[dict[str, object]]) -> str:
    return json.dumps({"id": 222, "name": "Enforce Blocking Issues", "steps": steps})


class TestGetFailedSteps:
    def test_returns_only_failed_steps_with_names(self):
        steps = [
            {"number": 1, "name": "Set up job", "conclusion": "success"},
            {"number": 2, "name": "Check for blocking issues", "conclusion": "failure"},
            {"number": 3, "name": "Post checkout", "conclusion": "skipped"},
        ]
        with patch("get_pr_check_logs.subprocess.run", return_value=_completed(_job_json(steps))):
            result = get_failed_steps("o", "r", "222")
        assert result == {
            "Steps": [{"Number": 2, "Name": "Check for blocking issues", "Conclusion": "failure"}]
        }

    def test_counts_cancelled_and_timed_out_steps(self):
        steps = [
            {"number": 1, "name": "a", "conclusion": "cancelled"},
            {"number": 2, "name": "b", "conclusion": "timed_out"},
        ]
        with patch("get_pr_check_logs.subprocess.run", return_value=_completed(_job_json(steps))):
            result = get_failed_steps("o", "r", "222")
        assert [s["Name"] for s in result["Steps"]] == ["a", "b"]

    def test_job_with_no_failed_step_returns_empty_list(self):
        steps = [{"number": 1, "name": "a", "conclusion": "success"}]
        with patch("get_pr_check_logs.subprocess.run", return_value=_completed(_job_json(steps))):
            assert get_failed_steps("o", "r", "222") == {"Steps": []}

    def test_queries_the_job_endpoint(self):
        with patch(
            "get_pr_check_logs.subprocess.run", return_value=_completed(_job_json([]))
        ) as run_mock:
            get_failed_steps("o", "r", "222")
        assert run_mock.call_args.args[0] == ["gh", "api", "repos/o/r/actions/jobs/222"]
        assert run_mock.call_args.kwargs["encoding"] == "utf-8"
        assert run_mock.call_args.kwargs["errors"] == "replace"

    def test_api_error_is_reported_not_raised(self):
        with patch(
            "get_pr_check_logs.subprocess.run", return_value=_completed(stderr="HTTP 404", rc=1)
        ):
            result = get_failed_steps("o", "r", "222")
        assert result["Steps"] == []
        assert "HTTP 404" in result["Error"]

    def test_invalid_json_is_reported(self):
        with patch("get_pr_check_logs.subprocess.run", return_value=_completed("not json")):
            result = get_failed_steps("o", "r", "222")
        assert result["Steps"] == []
        assert "Error" in result

    @pytest.mark.parametrize("payload", ["[]", "{}", '{"steps": "x"}'])
    def test_payload_without_steps_list_is_reported(self, payload):
        with patch("get_pr_check_logs.subprocess.run", return_value=_completed(payload)):
            result = get_failed_steps("o", "r", "222")
        assert result["Steps"] == []
        assert "steps" in result["Error"]

    def test_non_dict_step_entries_are_ignored(self):
        payload = json.dumps({"steps": ["x", {"number": 1, "name": "a", "conclusion": "failure"}]})
        with patch("get_pr_check_logs.subprocess.run", return_value=_completed(payload)):
            result = get_failed_steps("o", "r", "222")
        assert [s["Name"] for s in result["Steps"]] == ["a"]

    @pytest.mark.parametrize(
        "exc", [subprocess.TimeoutExpired(cmd="gh", timeout=60), OSError("gh missing")]
    )
    def test_subprocess_failure_is_reported(self, exc):
        with patch("get_pr_check_logs.subprocess.run", side_effect=exc):
            result = get_failed_steps("o", "r", "222")
        assert result["Steps"] == []
        assert "Error" in result


class TestCheckLogsFailedSteps:
    def _check(self, url: str = _GHA_URL) -> dict[str, object]:
        return {"Name": "Enforce Blocking Issues", "DetailsUrl": url, "Conclusion": "FAILURE"}

    def test_failed_step_names_are_attached_to_the_check(self):
        steps = {
            "Steps": [{"Number": 2, "Name": "Check for blocking issues", "Conclusion": "failure"}]
        }
        with (
            patch("get_pr_check_logs.get_failed_steps", return_value=steps),
            patch(
                "get_pr_check_logs.fetch_workflow_run_logs",
                return_value={
                    "Success": True,
                    "Content": "##[error]boom",
                    "Source": "job",
                    "Scope": "job",
                },
            ),
        ):
            [result] = get_check_logs("o", "r", [self._check()], 160, 30)
        assert result["FailedSteps"] == steps["Steps"]
        assert "FailedStepsError" not in result

    def test_step_lookup_error_is_surfaced_and_logs_still_returned(self):
        with (
            patch(
                "get_pr_check_logs.get_failed_steps",
                return_value={"Steps": [], "Error": "HTTP 404"},
            ),
            patch(
                "get_pr_check_logs.fetch_workflow_run_logs",
                return_value={
                    "Success": True,
                    "Content": "##[error]boom",
                    "Source": "job",
                    "Scope": "job",
                },
            ),
        ):
            [result] = get_check_logs("o", "r", [self._check()], 160, 30)
        assert result["FailedSteps"] == []
        assert result["FailedStepsError"] == "HTTP 404"
        assert result["Snippets"]

    def test_steps_survive_a_log_fetch_failure(self):
        steps = {"Steps": [{"Number": 2, "Name": "s", "Conclusion": "failure"}]}
        with (
            patch("get_pr_check_logs.get_failed_steps", return_value=steps),
            patch(
                "get_pr_check_logs.fetch_workflow_run_logs",
                return_value={"Success": False, "Error": "gone", "Source": "none"},
            ),
        ):
            [result] = get_check_logs("o", "r", [self._check()], 160, 30)
        assert result["LogSource"] == "error"
        assert result["FailedSteps"] == steps["Steps"]

    def test_run_url_without_job_id_skips_the_step_lookup(self):
        with (
            patch("get_pr_check_logs.get_failed_steps") as steps_mock,
            patch(
                "get_pr_check_logs.fetch_workflow_run_logs",
                return_value={
                    "Success": True,
                    "Content": "ok",
                    "Source": "run-failed",
                    "Scope": "run",
                },
            ),
        ):
            [result] = get_check_logs(
                "o", "r", [self._check("https://github.com/o/r/actions/runs/111")], 160, 30
            )
        steps_mock.assert_not_called()
        assert "FailedSteps" not in result

    def test_external_check_skips_the_step_lookup(self):
        with patch("get_pr_check_logs.get_failed_steps") as steps_mock:
            [result] = get_check_logs("o", "r", [self._check("https://circleci.com/b/1")], 160, 30)
        steps_mock.assert_not_called()
        assert result["LogSource"] == "external"


class TestChecksScriptFailurePassthrough:
    """get_pr_checks.py exit codes pass through unchanged (ADR-035)."""

    @staticmethod
    def _run_with_checks_exit(rc, error_type, capsys):
        envelope = json.dumps(
            {"Success": False, "Error": {"Message": "boom", "Code": rc, "Type": error_type}}
        )
        with (
            patch("get_pr_check_logs.assert_gh_authenticated"),
            patch(
                "get_pr_check_logs.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "get_pr_check_logs.subprocess.run",
                return_value=_completed(stdout=envelope, rc=rc),
            ),
        ):
            result = main(["--pull-request", "999"])
        return result, json.loads(capsys.readouterr().out)

    def test_pr_not_found_exits_3_and_keeps_not_found_type(self, capsys):
        rc, output = self._run_with_checks_exit(3, "NotFound", capsys)
        assert rc == 3
        assert output["Error"]["Type"] == "NotFound"

    def test_config_error_still_exits_2(self, capsys):
        rc, output = self._run_with_checks_exit(2, "InvalidParams", capsys)
        assert rc == 2
        assert output["Error"]["Type"] == "InvalidParams"


# ---------------------------------------------------------------------------
# Tests: job scope, fallback reason, and run mode (issue #7834)
# ---------------------------------------------------------------------------

fetch_workflow_run_logs = _mod.fetch_workflow_run_logs
_ESCAPE_REFUSAL = (
    "the response contains terminal escape sequences; "
    "pass --allow-escape-sequences to output it anyway"
)


class _FakeGh:
    """Answer gh log commands by scope and record every argv."""

    def __init__(self, job=None, job_view=None, run_failed=None, run_full=None):
        refused = _completed(stderr="refused", rc=1)
        self.answers = {
            "job": job or refused,
            "job_view": job_view or refused,
            "run_failed": run_failed or refused,
            "run_full": run_full or refused,
        }
        self.calls: list[list[str]] = []

    def __call__(self, cmd, **_kwargs):
        self.calls.append(cmd)
        if cmd[1] == "api":
            answer = self.answers["job"]
            answer = answer(cmd) if callable(answer) else answer
        elif "--job" in cmd:
            answer = self.answers["job_view"]
        else:
            answer = self.answers["run_failed" if "--log-failed" in cmd else "run_full"]
        if isinstance(answer, Exception):
            raise answer
        return answer


def _fetch(gh: _FakeGh, job_id: str | None = "222") -> dict[str, object]:
    with patch("get_pr_check_logs.subprocess.run", side_effect=gh):
        return fetch_workflow_run_logs("o", "r", "111", job_id)


class TestLogScope:
    def test_job_log_is_read_past_the_escape_sequence_refusal(self):
        """gh refuses coloured logs without the flag; that lost job scope in #7834."""

        def coloured_log(cmd):
            if "--allow-escape-sequences" not in cmd:
                return _completed(stderr=_ESCAPE_REFUSAL, rc=1)
            return _completed("\x1b[31;1mERROR: boom\x1b[0m\n")

        gh = _FakeGh(job=coloured_log, run_failed=_completed("whole run"))
        assert _fetch(gh) == {
            "Success": True,
            "Content": "ERROR: boom\n",
            "Source": "job",
            "Scope": "job",
        }

    def test_older_gh_without_the_flag_is_retried_plain(self):
        def old_gh(cmd):
            if "--allow-escape-sequences" in cmd:
                return _completed(stderr="unknown flag: --allow-escape-sequences", rc=1)
            return _completed("log")

        gh = _FakeGh(job=old_gh)
        result = _fetch(gh)
        assert (result["Source"], result["Content"]) == ("job", "log")
        assert len(gh.calls) == 2

    def test_other_api_errors_are_not_retried_plain(self):
        gh = _FakeGh(job=_completed(stderr="HTTP 410", rc=1), job_view=_completed("log"))
        assert _fetch(gh)["Source"] == "job-failed"
        assert sum(cmd[1] == "api" for cmd in gh.calls) == 1

    @pytest.mark.parametrize(
        "sequence",
        ["\x1b[31m", "\x1b[2K", "\x1b[?25l", "\x1b]0;title\x07", "\x1b]8;;http://x\x1b\\", "\x1bM"],
    )
    def test_escape_sequences_are_stripped(self, sequence):
        assert _fetch(_FakeGh(job=_completed(f"a{sequence}b")))["Content"] == "ab"

    def test_blob_storage_error_with_exit_zero_is_not_a_log(self):
        blob = _completed("error connecting to example.blob.core.windows.net\ncheck status\n")
        result = _fetch(_FakeGh(job=blob, run_failed=_completed("whole run")))
        assert result["Scope"] == "run"
        assert "error connecting to example.blob" in str(result["ScopeReason"])
        assert "check status" not in str(result["ScopeReason"])

    def test_run_fallback_states_scope_and_every_reason(self):
        gh = _FakeGh(
            job=_completed(stderr="HTTP 410: gone", rc=1),
            job_view=subprocess.TimeoutExpired(cmd="gh", timeout=60),
            run_failed=_completed("whole run"),
        )
        result = _fetch(gh)
        assert (result["Source"], result["Scope"]) == ("run-failed", "run")
        assert "HTTP 410: gone" in str(result["ScopeReason"])
        assert "timed out" in str(result["ScopeReason"])

    def test_full_run_log_is_the_last_resort(self):
        result = _fetch(_FakeGh(run_full=_completed("everything")))
        assert (result["Source"], result["Scope"]) == ("run-full", "run")

    def test_run_request_without_a_job_needs_no_reason(self):
        result = _fetch(_FakeGh(run_failed=_completed("whole run")), job_id=None)
        assert result["Scope"] == "run"
        assert "ScopeReason" not in result

    def test_total_failure_names_each_error(self):
        result = _fetch(
            _FakeGh(
                job=_completed(""),
                job_view=_completed(rc=1),
                run_full=OSError("gh missing"),
            )
        )
        assert result["Success"] is False
        for text in ("empty log", "gh exited 1", "gh missing"):
            assert text in str(result["Error"])

    def test_scope_and_reason_reach_the_check_result_and_summary(self):
        check = {"Name": "j", "DetailsUrl": _GHA_URL, "Conclusion": "FAILURE"}
        gh = _FakeGh(run_failed=_completed("##[error]boom"))
        with (
            patch("get_pr_check_logs.get_failed_steps", return_value={"Steps": []}),
            patch("get_pr_check_logs.subprocess.run", side_effect=gh),
        ):
            logs = get_check_logs("o", "r", [check], 160, 30)
        assert logs[0]["LogScope"] == "run"
        assert "refused" in str(logs[0]["LogScopeReason"])
        assert "1 show the log of the whole run" in _mod._check_log_summary(logs)


def _job(job_id: int, name: str, conclusion: str | None, run_id: int = 111) -> dict[str, object]:
    return {
        "id": job_id,
        "run_id": run_id,
        "name": name,
        "status": "completed" if conclusion else "in_progress",
        "conclusion": conclusion,
        "html_url": f"https://github.com/o/r/actions/runs/{run_id}/job/{job_id}",
    }


def _run_mode(capsys, args, jobs=(), run=None, errors=None):
    """Run main in run mode against fake REST answers and per-job logs."""
    jobs = list(jobs)
    run = run or {"id": 111, "status": "completed", "conclusion": "failure"}

    def fake_get(endpoint, timeout=30):
        for part, error in (errors or {}).items():
            if endpoint.endswith(part) or part in endpoint.split("/")[-1]:
                return None, error
        if "/jobs?" in endpoint:
            page = int(endpoint.rsplit("page=", 1)[1])
            return {"jobs": jobs[(page - 1) * 100 : page * 100]}, ""
        if "/actions/jobs/" in endpoint:
            wanted = int(endpoint.rsplit("/", 1)[1])
            return next(j for j in jobs if j["id"] == wanted), ""
        return run, ""

    def job_log(cmd):
        return _completed(f"##[error]log of {cmd[2].split('/')[-2]}")

    with (
        patch("get_pr_check_logs.gh_api_get", side_effect=fake_get),
        patch("get_pr_check_logs.get_failed_steps", return_value={"Steps": []}),
        patch("get_pr_check_logs.subprocess.run", side_effect=_FakeGh(job=job_log)),
    ):
        rc = _run_main(args)
    return rc, json.loads(capsys.readouterr().out)


class TestRunMode:
    _JOBS = (
        _job(1, "split-1", "success"),
        _job(2, "split-2", "failure"),
        _job(3, "seed", "timed_out"),
    )

    def test_each_failed_job_returns_its_own_log(self, capsys):
        rc, out = _run_mode(capsys, ["--run-id", "111"], self._JOBS)
        assert rc == 0
        data = out["Data"]
        assert (data["RunId"], data["RunConclusion"], data["PullRequest"]) == (111, "failure", None)
        assert data["FailingChecks"] == 2
        found = {c["Name"]: (c["LogScope"], c["Snippets"][0]["Context"]) for c in data["CheckLogs"]}
        assert found == {
            "split-2": ("job", "##[error]log of 2"),
            "seed": ("job", "##[error]log of 3"),
        }

    def test_job_id_reads_only_that_job(self, capsys):
        rc, out = _run_mode(capsys, ["--run-id", "111", "--job-id", "3"], self._JOBS)
        assert rc == 0
        assert [c["Name"] for c in out["Data"]["CheckLogs"]] == ["seed"]

    def test_check_name_narrows_a_run(self, capsys):
        rc, out = _run_mode(capsys, ["--run-id", "111", "--check-name", "SPLIT-2"], self._JOBS)
        assert rc == 0
        assert [c["Name"] for c in out["Data"]["CheckLogs"]] == ["split-2"]

    def test_failed_job_on_the_second_page_is_found(self, capsys):
        jobs = [_job(n, f"j{n}", "success") for n in range(1, 101)] + [_job(500, "late", "failure")]
        rc, out = _run_mode(capsys, ["--run-id", "111"], jobs)
        assert rc == 0
        assert [c["Name"] for c in out["Data"]["CheckLogs"]] == ["late"]

    def test_job_of_another_run_exits_1(self, capsys):
        rc, out = _run_mode(
            capsys, ["--run-id", "111", "--job-id", "9"], [_job(9, "x", "failure", run_id=8)]
        )
        assert rc == 1
        assert "belongs to run 8" in out["Error"]["Message"]

    @pytest.mark.parametrize(
        ("args", "errors", "kind"),
        [
            (["--run-id", "111"], {"runs/111": "gh: Not Found (HTTP 404)"}, "NotFound"),
            (["--run-id", "111"], {"runs/111": "HTTP 502"}, "ApiError"),
            (["--run-id", "111"], {"jobs?": "HTTP 502"}, "ApiError"),
            (["--run-id", "111", "--job-id", "9"], {"jobs/9": "HTTP 404"}, "NotFound"),
        ],
    )
    def test_read_failure_exits_3(self, capsys, args, errors, kind):
        rc, out = _run_mode(capsys, args, self._JOBS, errors=errors)
        assert rc == 3
        assert out["Error"]["Type"] == kind

    def test_malformed_jobs_page_exits_3(self, capsys):
        answers = [({"status": "completed"}, ""), ([], "")]
        with patch("get_pr_check_logs.gh_api_get", side_effect=answers):
            rc = _run_main(["--run-id", "111"])
        assert rc == 3
        assert "no jobs list" in json.loads(capsys.readouterr().out)["Error"]["Message"]

    @pytest.mark.parametrize(
        ("run", "jobs", "args", "message"),
        [
            (("completed", "success"), [_job(1, "a", "success")], [], "concluded success"),
            (("completed", "startup_failure"), [], [], "concluded startup_failure"),
            (("in_progress", None), [_job(1, "a", None)], [], "is in_progress"),
            (("completed", "failure"), [_job(1, "a", "success")], ["--job-id", "1"], "Job 1 of"),
        ],
    )
    def test_no_failed_job_message_states_the_run_result(self, capsys, run, jobs, args, message):
        state = {"status": run[0], "conclusion": run[1]}
        rc, out = _run_mode(capsys, ["--run-id", "111", *args], jobs, run=state)
        assert rc == 0
        assert out["Data"]["FailingChecks"] == 0
        assert message in out["Data"]["Message"]

    @pytest.mark.parametrize(
        ("args", "message"),
        [
            (["--job-id", "2"], "--job-id requires --run-id"),
            (["--run-id", "1", "--pull-request", "2"], "cannot be combined"),
            (["--run-id", "1", "--checks-input", "-"], "cannot be combined"),
            (["--run-id", "-1"], "must be positive"),
            (["--run-id", "1", "--job-id", "-1"], "must be positive"),
        ],
    )
    def test_conflicting_inputs_exit_1(self, capsys, args, message):
        assert _run_main(args) == 1
        assert message in json.loads(capsys.readouterr().out)["Error"]["Message"]

    def test_empty_stdin_without_a_pull_request_exits_1(self, capsys):
        with patch("get_pr_check_logs.sys.stdin.read", return_value=""):
            assert _run_main(["--checks-input", "-"]) == 1
        assert "is required" in json.loads(capsys.readouterr().out)["Error"]["Message"]

    @pytest.mark.parametrize(("args", "rest_only"), [(["--run-id", "1"], True), ([], False)])
    def test_only_run_mode_accepts_a_rest_only_session(self, args, rest_only):
        with patch(
            "get_pr_check_logs.assert_gh_authenticated", side_effect=SystemExit(4)
        ) as auth_mock:
            with pytest.raises(SystemExit):
                main(args)
        auth_mock.assert_called_once_with(rest_only=rest_only)
