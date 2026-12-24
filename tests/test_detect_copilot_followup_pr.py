"""Tests for detect_copilot_followup_pr.py skill script."""

from __future__ import annotations

import json
import subprocess
from unittest.mock import patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(".claude/skills/github/scripts/pr/detect_copilot_followup_pr.py")
main = _mod.main
build_parser = _mod.build_parser
# Alias to avoid pytest collecting this as a test function
check_followup_pattern = _mod.test_followup_pattern
compare_diff_content = _mod.compare_diff_content


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


# ---------------------------------------------------------------------------
# Tests: build_parser
# ---------------------------------------------------------------------------


class TestBuildParser:
    def test_pr_number_required(self):
        with pytest.raises(SystemExit):
            build_parser().parse_args([])

    def test_valid_args(self):
        args = build_parser().parse_args(["--pr-number", "42"])
        assert args.pr_number == 42


# ---------------------------------------------------------------------------
# Tests: test_followup_pattern
# ---------------------------------------------------------------------------


class TestFollowupPattern:
    def test_matches_copilot_branch(self):
        pr = {"headRefName": "copilot/sub-pr-42"}
        assert check_followup_pattern(pr) is True

    def test_matches_specific_original_pr(self):
        pr = {"headRefName": "copilot/sub-pr-42"}
        assert check_followup_pattern(pr, 42) is True

    def test_rejects_different_original_pr(self):
        pr = {"headRefName": "copilot/sub-pr-42"}
        assert check_followup_pattern(pr, 99) is False

    def test_rejects_non_copilot_branch(self):
        pr = {"headRefName": "feat/something"}
        assert check_followup_pattern(pr) is False

    def test_rejects_branch_with_suffix(self):
        pr = {"headRefName": "copilot/sub-pr-42-extra"}
        assert check_followup_pattern(pr) is False


# ---------------------------------------------------------------------------
# Tests: compare_diff_content
# ---------------------------------------------------------------------------


class TestCompareDiffContent:
    def test_empty_diff_is_duplicate(self):
        result = compare_diff_content("o", "r", "", [], 42)
        assert result["category"] == "DUPLICATE"

    def test_no_overlap_is_independent(self):
        diff = "diff --git a/new_file.py b/new_file.py\n+something"
        result = compare_diff_content("o", "r", diff, [], 0)
        assert result["category"] == "INDEPENDENT"

    def test_high_overlap_is_duplicate(self):
        diff = (
            "diff --git a/file1.py b/file1.py\n+change\ndiff --git a/file2.py b/file2.py\n+change"
        )
        commits = [
            {"changedFiles": ["file1.py", "file2.py"]},
        ]
        result = compare_diff_content("o", "r", diff, commits, 0)
        assert result["category"] == "DUPLICATE"
        assert result["similarity"] >= 80


# ---------------------------------------------------------------------------
# Tests: main
# ---------------------------------------------------------------------------


class TestMain:
    def test_not_authenticated_exits_4(self):
        with patch(
            "detect_copilot_followup_pr.assert_gh_authenticated",
            side_effect=SystemExit(4),
        ):
            with pytest.raises(SystemExit) as exc:
                main(["--pr-number", "1"])
            assert exc.value.code == 4

    def test_no_followups_found(self, capsys):
        with (
            patch(
                "detect_copilot_followup_pr.assert_gh_authenticated",
            ),
            patch(
                "detect_copilot_followup_pr.resolve_repo_params",
                return_value=RepoInfo(owner="o", repo="r"),
            ),
            patch(
                "subprocess.run",
                return_value=_completed(stdout="[]", rc=0),
            ),
        ):
            rc = main(["--pr-number", "42"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["found"] is False

    def test_followup_found_reports_one_analysis_per_pr(self, capsys):
        followup = {
            "number": 43,
            "title": "Follow up",
            "headRefName": "copilot/sub-pr-42",
            "baseRefName": "main",
            "author": {"login": "copilot"},
            "createdAt": "2026-01-01T00:00:00Z",
        }
        module = "detect_copilot_followup_pr"

        def _gh(cmd, **_kwargs):
            answer = [followup] if cmd[1:3] == ["pr", "list"] else {}
            return _completed(stdout=json.dumps(answer), rc=0)

        with (
            patch(f"{module}.assert_gh_authenticated"),
            patch(f"{module}.resolve_repo_params", return_value=RepoInfo(owner="o", repo="r")),
            patch(f"{module}.get_copilot_announcement", return_value=None),
            patch(f"{module}.get_followup_pr_diff", return_value=""),
            patch(f"{module}.get_original_pr_commits", return_value=[]),
            patch("subprocess.run", side_effect=_gh),
        ):
            rc = main(["--pr-number", "42"])
        assert rc == 0
        output = json.loads(capsys.readouterr().out)
        assert output["found"] is True
        assert [item["followUpPRNumber"] for item in output["analysis"]] == [43]
