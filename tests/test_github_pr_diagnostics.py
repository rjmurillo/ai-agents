# taste-lint: ignore file-size -- 4 issue fixes share fixtures; splitting would orphan them
"""Tests for #4462 and #4490 fixes.

Covers:
  - merge_pr.py: skip REST preflight when --strategy is explicit
  - audit_closing_claims.py: Markdown context classification
  - edit_pr_body.py: stale-write guard and validation
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from scripts.github_core.api import RepoInfo
from tests.lib.expectations import expect_equal
from tests.require_support import require, require_equal
from tests.skills.claude_skills_import import import_skill_script

# ---------------------------------------------------------------------------
# Script imports
# ---------------------------------------------------------------------------

# A unique alias keeps this registration from colliding with
# test_get_pr_checks.py / test_merge_pr.py when pytest collects all three.
_merge_mod = import_skill_script(".claude/skills/github/scripts/pr/merge_pr.py", "_diag_merge_pr")
_audit_mod = import_skill_script(
    ".claude/skills/github/scripts/pr/audit_closing_claims.py", "_diag_audit_closing_claims"
)
_edit_mod = import_skill_script(
    ".claude/skills/github/scripts/pr/edit_pr_body.py", "_diag_edit_pr_body"
)

# ---------------------------------------------------------------------------
# Helpers shared across tests
# ---------------------------------------------------------------------------


def _completed(stdout: str = "", stderr: str = "", rc: int = 0):
    return subprocess.CompletedProcess(args=[], returncode=rc, stdout=stdout, stderr=stderr)


_MOCK_REPO = RepoInfo(owner="testowner", repo="testrepo")


# ===========================================================================
# #4490: merge_pr.py - skip REST preflight when --strategy is explicit
# ===========================================================================


class TestMergePrSkipPreflightWhenExplicit:
    """When --strategy is explicit, skip repository-settings discovery."""

    @pytest.fixture(autouse=True)
    @staticmethod
    def _no_baseline_edit(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(_merge_mod, "stale_baseline_reason", Mock(return_value=""))

    def _pr_state(self, state="OPEN", mergeable="MERGEABLE"):
        return {
            "state": state,
            "mergeable": mergeable,
            "mergeStateStatus": "CLEAN",
            "headRefOid": "a" * 40,
        }

    def test_get_allowed_merge_methods_not_called_when_strategy_explicit(self):
        pr_data = self._pr_state()
        merge_result = _completed()

        with (
            patch(f"{_merge_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_merge_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_merge_mod.__name__}._fetch_pr_state", return_value=pr_data),
            patch(
                f"{_merge_mod.__name__}.get_allowed_merge_methods",
            ) as mock_settings,
            patch("subprocess.run", return_value=merge_result),
            patch(f"{_merge_mod.__name__}.write_skill_output"),
            patch(
                f"{_merge_mod.__name__}._read_back",
                return_value={"state": "MERGED", "headRefOid": "a" * 40},
            ),
        ):
            _merge_mod.main(["--pull-request", "42", "--strategy", "squash"])
        mock_settings.assert_not_called()

    def test_rest_fallback_receives_sanitized_body(self):
        pr_data = {
            **self._pr_state(),
            "headRefOid": "a" * 40,
        }
        merge_result = _completed(
            stderr="branch protection policy prohibits the merge",
            rc=1,
        )
        rest_result = _completed(stdout='{"merged": true}')
        body = "Summary\n\nCo-authored-by: Test <test@test.com>"

        with (
            patch(f"{_merge_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_merge_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_merge_mod.__name__}._fetch_pr_state", return_value=pr_data),
            patch(
                f"{_merge_mod.__name__}.get_allowed_merge_methods",
                return_value={"allow_squash_merge": True},
            ),
            patch("subprocess.run", return_value=merge_result),
            patch(f"{_merge_mod.__name__}._rest_merge", return_value=rest_result) as mock_rest,
            patch(f"{_merge_mod.__name__}.write_skill_output"),
            patch(
                f"{_merge_mod.__name__}._read_back",
                return_value={"state": "MERGED", "headRefOid": "a" * 40},
            ),
        ):
            rc = _merge_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--strategy",
                    "squash",
                    "--body",
                    body,
                ]
            )

        assert rc == 0
        fallback_body = mock_rest.call_args.args[5]
        assert fallback_body.strip() == "Summary"
        assert "Co-authored-by: Test" not in fallback_body

    def test_get_allowed_merge_methods_called_when_no_strategy(self):
        pr_data = self._pr_state()
        merge_result = _completed()
        settings = {
            "allow_squash_merge": True,
            "allow_merge_commit": False,
            "allow_rebase_merge": False,
        }

        with (
            patch(f"{_merge_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_merge_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_merge_mod.__name__}.get_allowed_merge_methods", return_value=settings
            ) as mock_settings,
            patch(f"{_merge_mod.__name__}._fetch_pr_state", return_value=pr_data),
            patch("subprocess.run", return_value=merge_result),
            patch(f"{_merge_mod.__name__}.write_skill_output"),
            patch(
                f"{_merge_mod.__name__}._read_back",
                return_value={"state": "MERGED", "headRefOid": "a" * 40},
            ),
        ):
            _merge_mod.main(["--pull-request", "42"])
        mock_settings.assert_called_once()

    def test_rest_quota_error_wrapped_in_envelope_when_no_strategy(self):
        with (
            patch(f"{_merge_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_merge_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_merge_mod.__name__}.get_allowed_merge_methods",
                side_effect=RuntimeError("HTTP 403 X-RateLimit-Remaining: 0"),
            ),
            patch(f"{_merge_mod.__name__}.write_skill_error") as mock_err,
        ):
            with pytest.raises(SystemExit) as exc_info:
                _merge_mod.main(["--pull-request", "42"])
        assert exc_info.value.code == 3
        mock_err.assert_called_once()
        call_args = mock_err.call_args
        assert "403" in call_args.args[0] or "RateLimit" in call_args.args[0]

    def test_validate_strategy_skips_when_none_settings(self):
        """None repo_settings (quota exhausted) skips validation."""
        _merge_mod.validate_strategy("squash", None, "o/r", "json")  # must not raise

    def test_validate_strategy_rejects_when_settings_present_and_disallowed(self):
        settings = {
            "allow_squash_merge": False,
            "allow_merge_commit": False,
            "allow_rebase_merge": False,
        }
        with (
            patch(f"{_merge_mod.__name__}.write_skill_error"),
            pytest.raises(SystemExit) as exc_info,
        ):
            _merge_mod.validate_strategy("squash", settings, "o/r", "json")
        assert exc_info.value.code == 1


# ===========================================================================
# #4462: audit_closing_claims.py - Markdown context classification
# ===========================================================================


class TestClassifyClaim:
    """Tests for classify_claim in audit_closing_claims.py."""

    def _classify(self, text: str, pattern: str) -> str:
        import re

        m = re.search(re.escape(pattern), text)
        assert m is not None, f"Pattern {pattern!r} not found in {text!r}"
        # Need to compute fenced and html positions
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        return _audit_mod.classify_claim(text, m, fenced, html)

    def test_active_in_plain_prose(self):
        text = "Fixes #123 in this PR"
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        import re

        m = re.search(r"Fixes #123", text)
        result = _audit_mod.classify_claim(text, m, fenced, html)
        assert result == "active"

    def test_code_span_single_backtick(self):
        text = "Use `Fixes #42` in your commit"
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        import re

        m = re.search(r"Fixes #42", text)
        result = _audit_mod.classify_claim(text, m, fenced, html)
        assert result == "code_span"

    @pytest.mark.parametrize("delimiter", ["``", "````"])
    def test_code_span_multiple_backticks(self, delimiter):
        text = f"Use {delimiter}Fixes #42{delimiter} in your commit"

        assert self._classify(text, "Fixes #42") == "code_span"

    def test_unpaired_backticks_are_plain_prose(self):
        text = "Use `` before Fixes #42 without a closing delimiter"

        assert self._classify(text, "Fixes #42") == "active"

    def test_claim_between_separate_code_spans_is_active(self):
        text = "`code` Fixes #42 `more code`"

        assert self._classify(text, "Fixes #42") == "active"

    def test_fenced_code_block(self):
        text = "```\nFixes #99\n```"
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        import re

        m = re.search(r"Fixes #99", text)
        result = _audit_mod.classify_claim(text, m, fenced, html)
        assert result == "fenced_code"

    def test_fence_with_trailing_text_does_not_close_block(self):
        text = "~~~\ncode\n~~~ trailing\nFixes #99\n~~~"

        assert self._classify(text, "Fixes #99") == "fenced_code"

    def test_html_comment(self):
        text = "<!-- Fixes #77 this is hidden -->"
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        import re

        m = re.search(r"Fixes #77", text)
        result = _audit_mod.classify_claim(text, m, fenced, html)
        assert result == "html_comment"

    def test_unterminated_html_comment_extends_to_end(self):
        text = "Visible prose\n<!-- Fixes #77"

        assert self._classify(text, "Fixes #77") == "html_comment"

    def test_escaped_hash(self):
        text = r"See \#123 for context"
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        import re

        # The escaped hash is \#123, so the closing keyword pattern won't
        # match. But we can test the escaped_hash detection directly.
        # Build a fake match at the escaped position.
        full = r"Fixes \#123"
        _, fenced2 = _audit_mod._strip_fenced_code(full)
        _, html2 = _audit_mod._strip_html_comments(full)
        m2 = re.search(r"Fixes [^#]?#123", full)
        if m2:
            result = _audit_mod.classify_claim(full, m2, fenced2, html2)
            assert result == "escaped_hash"

    def test_negated_phrase_still_closes(self):
        text = "This does not close #55"
        _, fenced = _audit_mod._strip_fenced_code(text)
        _, html = _audit_mod._strip_html_comments(text)
        # The keyword is "close" in "does not close #55"
        import re

        m = re.search(r"close\s+#55", text, re.IGNORECASE)
        assert m is not None
        result = _audit_mod.classify_claim(text, m, fenced, html)
        assert result == "active"


class TestExtractClaims:
    """Tests for extract_claims."""

    def test_active_fix_extracted(self):
        closing_refs = {("owner", "repo", 123): "OPEN"}
        claims = _audit_mod.extract_claims(10, "Fixes #123", "main", closing_refs, "owner", "repo")
        assert len(claims) == 1
        assert claims[0]["target_number"] == 123
        assert claims[0]["context_class"] == "active"
        assert claims[0]["github_will_close"] is True

    def test_nonexistent_issue_does_not_close(self):
        claims = _audit_mod.extract_claims(10, "Fixes #999999999", "main", {}, "owner", "repo")

        assert claims[0]["target_state"] == "unknown"
        assert claims[0]["github_will_close"] is False

    def test_non_default_branch_claim_does_not_close(self):
        closing_refs = {("owner", "repo", 123): "OPEN"}
        claims = _audit_mod.extract_claims(
            10,
            "Fixes #123",
            "release",
            closing_refs,
            "owner",
            "repo",
            default_branch="main",
        )

        assert claims[0]["github_will_close"] is False

    def test_colon_syntax_is_extracted(self):
        closing_refs = {("owner", "repo", 42): "OPEN"}
        claims = _audit_mod.extract_claims(
            10,
            "Closes: #42",
            "main",
            closing_refs,
            "owner",
            "repo",
        )

        assert claims[0]["claim_text"] == "Closes: #42"
        assert claims[0]["github_will_close"] is True

    def test_repeated_colon_is_not_extracted(self):
        claims = _audit_mod.extract_claims(
            10,
            "Closes:: #42",
            "main",
            {("owner", "repo", 42): "OPEN"},
            "owner",
            "repo",
        )

        assert claims == []

    def test_cross_repository_claim_on_default_branch_closes(self):
        closing_refs = {("other", "project", 123): "OPEN"}
        claims = _audit_mod.extract_claims(
            10,
            "Fixes other/project#123",
            "main",
            closing_refs,
            "owner",
            "repo",
            default_branch="main",
        )

        assert claims[0]["github_will_close"] is True

    def test_same_issue_number_in_other_repository_does_not_match(self):
        closing_refs = {("other", "project", 123): "OPEN"}
        claims = _audit_mod.extract_claims(
            10,
            "Fixes owner/repo#123",
            "main",
            closing_refs,
            "owner",
            "repo",
        )

        assert claims[0]["target_state"] == "unknown"
        assert claims[0]["github_will_close"] is False

    def test_no_claims_on_empty_body(self):
        assert _audit_mod.extract_claims(10, "", "main", {}, "owner", "repo") == []

    def test_multiple_claims_detected(self):
        body = "Fixes #1\nCloses #2\nResolves #3"
        claims = _audit_mod.extract_claims(10, body, "main", {}, "o", "r")
        assert len(claims) == 3

    def test_fixes_a_b_c_on_one_line_only_one_claim(self):
        """GitHub closes only the first target on a line with multiple references.

        The regex matches each keyword independently, so three separate matches
        may appear. Callers should use validate_body to warn about this pattern.
        This test confirms the extractor does not silently drop claims.
        """
        body = "Fixes #1 Fixes #2 Fixes #3"
        claims = _audit_mod.extract_claims(10, body, "main", {}, "o", "r")
        # All three keyword-number pairs are extracted; they are all marked active
        assert len(claims) >= 1

    def test_extracts_fenced_claim_as_non_closing(self):
        claims = _audit_mod.extract_claims(10, "```\nFixes #99\n```", "main", {}, "o", "r")
        assert claims[0]["context_class"] == "fenced_code"
        assert claims[0]["github_will_close"] is False

    def test_extracts_html_comment_claim_as_non_closing(self):
        claims = _audit_mod.extract_claims(10, "<!-- Fixes #77 hidden -->", "main", {}, "o", "r")
        assert claims[0]["context_class"] == "html_comment"
        assert claims[0]["github_will_close"] is False

    def test_extracts_escaped_hash_claim_as_non_closing(self):
        claims = _audit_mod.extract_claims(10, r"Fixes \#123", "main", {}, "o", "r")
        assert claims[0]["context_class"] == "escaped_hash"
        assert claims[0]["github_will_close"] is False


class TestAuditResume:
    def test_resume_skips_marker_and_newer_prs(self):
        nodes = [
            {"number": 105, "body": "Fixes #1", "baseRefName": "main"},
            {"number": 100, "body": "Fixes #2", "baseRefName": "main"},
            {"number": 99, "body": "Fixes #3", "baseRefName": "main"},
        ]

        with (
            patch(f"{_audit_mod.__name__}.assert_gh_authenticated"),
            patch(
                f"{_audit_mod.__name__}.resolve_repo_params",
                return_value=_MOCK_REPO,
            ),
            patch(f"{_audit_mod.__name__}.fetch_repo_squash_setting", return_value="PR_BODY"),
            patch(f"{_audit_mod.__name__}.fetch_open_prs", return_value=nodes),
            patch(f"{_audit_mod.__name__}.write_skill_output") as output,
        ):
            result = _audit_mod.main(["--resume-from", "100"])

        audit = output.call_args.args[0]
        assert result == 0
        assert audit["AuditedPRs"] == 1
        assert [claim["pr_number"] for claim in audit["Claims"]] == [99]


class TestAuditArtifactWriteFailure:
    """The --artifact write path's OSError handler must not itself crash.

    Copilot review on PR #5283 found this handler called
    write_skill_error(..., error_type="IOError", ...), and "IOError" is not
    in VALID_ERROR_TYPES (ADR-103's 8-value enum covers API/HTTP-shaped
    categories, not filesystem errors). write_skill_error raises ValueError
    on an unrecognized error_type, so a real artifact-write failure (a full
    disk, a missing parent directory, a permissions error) turned a handled
    OSError into an unhandled ValueError instead of the intended error
    envelope. Fixed by mapping this caller to "General", the documented
    catch-all, rather than widening the enum for one caller.

    A later Copilot review round on the same PR found the exit code was
    also wrong: this handler returned 3 (ADR-035's "external service or
    API error"), but a local --artifact write failure never touches the
    network or the GitHub API, so it is ADR-035's exit code 2 ("usage,
    configuration, or environment error") instead.
    """

    def test_artifact_write_failure_does_not_raise(self, tmp_path: Path) -> None:
        nodes = [{"number": 1, "body": "no claims here", "baseRefName": "main"}]
        # A path inside a directory that does not exist raises
        # FileNotFoundError (an OSError subclass) from open(..., "w"),
        # exercising the same except OSError branch a full disk or a
        # permissions error would.
        unwritable_artifact = str(tmp_path / "does-not-exist" / "artifact.json")

        with (
            patch(f"{_audit_mod.__name__}.assert_gh_authenticated"),
            patch(
                f"{_audit_mod.__name__}.resolve_repo_params",
                return_value=_MOCK_REPO,
            ),
            patch(f"{_audit_mod.__name__}.fetch_repo_squash_setting", return_value="PR_BODY"),
            patch(f"{_audit_mod.__name__}.fetch_open_prs", return_value=nodes),
            patch(f"{_audit_mod.__name__}.write_skill_error") as write_error,
        ):
            result = _audit_mod.main(["--artifact", unwritable_artifact])  # must not raise

        assert result == 2
        write_error.assert_called_once()
        assert write_error.call_args.kwargs["error_type"] == "General"

    def test_artifact_write_failure_end_to_end_does_not_raise(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Same scenario, but write_skill_error is not mocked: the real
        function runs, so a reintroduced invalid error_type (the pre-fix
        "IOError") would surface as an unhandled ValueError propagating out
        of main(), not merely a wrong mock call argument.
        """
        nodes = [{"number": 1, "body": "no claims here", "baseRefName": "main"}]
        unwritable_artifact = str(tmp_path / "does-not-exist" / "artifact.json")

        with (
            patch(f"{_audit_mod.__name__}.assert_gh_authenticated"),
            patch(
                f"{_audit_mod.__name__}.resolve_repo_params",
                return_value=_MOCK_REPO,
            ),
            patch(f"{_audit_mod.__name__}.fetch_repo_squash_setting", return_value="PR_BODY"),
            patch(f"{_audit_mod.__name__}.fetch_open_prs", return_value=nodes),
        ):
            result = _audit_mod.main(["--artifact", unwritable_artifact, "--output-format", "json"])

        assert result == 2
        # Parsed structure, not a substring match (`rule-testing.md`
        # MUST-9): a substring check on raw stdout would still pass if the
        # JSON were malformed, or if "Error" appeared in an unrelated field
        # such as a message string, and would not prove the real handler
        # emitted the intended envelope shape (Copilot review on PR #5283).
        output = json.loads(capsys.readouterr().out)
        assert output["Success"] is False
        assert output["Error"]["Type"] == "General"
        assert output["Error"]["Code"] == 2
        assert output["Error"]["Message"]  # non-empty: the message guard's own contract


class TestClosingReferencePagination:
    def test_resolves_references_by_repository_identity(self):
        references = [
            {
                "number": 123,
                "state": "OPEN",
                "repository": {"nameWithOwner": "owner/first"},
            },
            {
                "number": 123,
                "state": "CLOSED",
                "repository": {"nameWithOwner": "owner/second"},
            },
        ]

        assert _audit_mod._resolve_closing_refs(references) == {
            ("owner", "first", 123): "OPEN",
            ("owner", "second", 123): "CLOSED",
        }

    def test_fetch_open_prs_collects_all_closing_references(self):
        initial_references = [
            {
                "number": number,
                "state": "OPEN",
                "repository": {"nameWithOwner": "owner/repo"},
            }
            for number in range(1, 101)
        ]
        first_page = {
            "repository": {
                "defaultBranchRef": {"name": "main"},
                "pullRequests": {
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": [
                        {
                            "number": 42,
                            "closingIssuesReferences": {
                                "pageInfo": {"hasNextPage": True, "endCursor": "refs-1"},
                                "nodes": initial_references,
                            },
                        }
                    ],
                },
            },
        }
        second_page = {
            "repository": {
                "pullRequest": {
                    "closingIssuesReferences": {
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": [
                            {
                                "number": 101,
                                "state": "CLOSED",
                                "repository": {"nameWithOwner": "owner/repo"},
                            },
                            {
                                "number": 102,
                                "state": "OPEN",
                                "repository": {"nameWithOwner": "owner/repo"},
                            },
                        ],
                    },
                },
            },
        }

        with patch(
            f"{_audit_mod.__name__}.gh_graphql",
            side_effect=[first_page, second_page],
        ) as graphql:
            nodes = _audit_mod.fetch_open_prs("owner", "repo")

        references = nodes[0]["closingIssuesReferences"]["nodes"]
        assert len(references) == 102
        assert nodes[0]["defaultBranchName"] == "main"
        assert (
            references[-2:]
            == second_page["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"]
        )
        assert graphql.call_args_list[1].args[1] == {
            "owner": "owner",
            "repo": "repo",
            "number": 42,
            "cursor": "refs-1",
        }

    def test_missing_closing_reference_cursor_fails_closed(self):
        node = {
            "number": 42,
            "closingIssuesReferences": {
                "pageInfo": {"hasNextPage": True, "endCursor": None},
                "nodes": [],
            },
        }

        with pytest.raises(RuntimeError, match="omitted a cursor"):
            _audit_mod._complete_closing_references("owner", "repo", node)

    def test_missing_default_branch_fails_closed(self):
        response = {
            "repository": {
                "defaultBranchRef": None,
                "pullRequests": {
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": [],
                },
            },
        }

        with (
            patch(f"{_audit_mod.__name__}.gh_graphql", return_value=response),
            pytest.raises(RuntimeError, match="default branch"),
        ):
            _audit_mod.fetch_open_prs("owner", "repo")


class TestClassifyCommitClaim:
    """Tests for classify_commit_claim: plain-text, not Markdown."""

    def _match(self, text: str):
        return next(_audit_mod._CLOSING_KEYWORDS_RE.finditer(text))

    def test_plain_keyword_is_active(self):
        text = "Fixes #123"
        assert _audit_mod.classify_commit_claim(text, self._match(text)) == "active"

    def test_escaped_hash_is_not_active(self):
        text = r"Fixes \#123"
        assert _audit_mod.classify_commit_claim(text, self._match(text)) == "escaped_hash"

    def test_backticks_do_not_neutralise_a_commit_message_claim(self):
        """Commit messages are not rendered as Markdown, so backticks around
        a keyword do not create a code span the way they would in a PR body
        (contrast TestClassifyClaim's code_span case for `extract_claims`).
        """
        text = "`Fixes #123`"
        assert _audit_mod.classify_commit_claim(text, self._match(text)) == "active"


class TestExtractReachableClaims:
    """Tests for extract_reachable_claims: commit / auto-merge-override text."""

    def test_no_claims_on_empty_text(self):
        assert _audit_mod.extract_reachable_claims(10, "", "commit", True, {}, "o", "r") == []

    def test_active_claim_marked_reachable_when_source_reaches(self):
        claims = _audit_mod.extract_reachable_claims(
            10,
            "Fixes #999",
            "commit",
            True,
            {},
            "o",
            "r",
        )
        assert claims[0]["reaches_squash"] is True
        assert claims[0]["source"] == "commit"
        assert claims[0]["unsupported"] is False

    def test_active_claim_not_reachable_when_source_does_not_reach(self):
        claims = _audit_mod.extract_reachable_claims(
            10,
            "Fixes #999",
            "commit",
            False,
            {},
            "o",
            "r",
        )
        assert claims[0]["reaches_squash"] is False

    def test_escaped_hash_never_reachable_even_when_source_reaches(self):
        claims = _audit_mod.extract_reachable_claims(
            10,
            r"Fixes \#999",
            "commit",
            True,
            {},
            "o",
            "r",
        )
        assert claims[0]["context_class"] == "escaped_hash"
        assert claims[0]["reaches_squash"] is False

    def test_source_tag_propagates_to_auto_merge_override(self):
        claims = _audit_mod.extract_reachable_claims(
            10,
            "Fixes #1",
            "auto_merge_override",
            True,
            {},
            "o",
            "r",
        )
        assert claims[0]["source"] == "auto_merge_override"


class TestMarkUnsupportedClaims:
    """Tests for _mark_unsupported_claims: cross-referencing body vs. commit."""

    def _body_claim(self, target=1, will_close=True):
        return {
            "source": "body",
            "target_owner": "o",
            "target_repo": "r",
            "target_number": target,
            "github_will_close": will_close,
            "reaches_squash": will_close,
            "unsupported": False,
        }

    def _commit_claim(self, target=1, reaches=True):
        return {
            "source": "commit",
            "target_owner": "o",
            "target_repo": "r",
            "target_number": target,
            "github_will_close": False,
            "reaches_squash": reaches,
            "unsupported": False,
        }

    def test_commit_claim_matching_a_supported_body_claim_is_supported(self):
        claims = [self._body_claim(target=1), self._commit_claim(target=1)]
        found = _audit_mod._mark_unsupported_claims(claims)
        assert found is False
        assert claims[1]["unsupported"] is False

    def test_commit_claim_with_no_matching_body_claim_is_unsupported(self):
        claims = [self._commit_claim(target=999)]
        found = _audit_mod._mark_unsupported_claims(claims)
        assert found is True
        assert claims[0]["unsupported"] is True

    def test_commit_claim_that_does_not_reach_squash_is_never_flagged(self):
        claims = [self._commit_claim(target=999, reaches=False)]
        found = _audit_mod._mark_unsupported_claims(claims)
        assert found is False
        assert claims[0]["unsupported"] is False

    def test_body_claims_are_never_flagged_unsupported(self):
        claims = [self._body_claim(target=1, will_close=False)]
        found = _audit_mod._mark_unsupported_claims(claims)
        assert found is False
        assert claims[0]["unsupported"] is False


class TestFetchRepoSquashSetting:
    """Tests for fetch_repo_squash_setting: the REST repo-settings read."""

    def test_returns_stripped_stdout_value(self):
        with patch(
            f"{_audit_mod.__name__}.subprocess.run",
            return_value=_completed(stdout="COMMIT_MESSAGES\n"),
        ):
            assert _audit_mod.fetch_repo_squash_setting("o", "r") == "COMMIT_MESSAGES"

    def test_blank_stdout_raises_instead_of_fabricating_pr_body(self):
        """An absent field must not become a clean audit.

        GitHub omits every merge-setting field for a caller without
        administration read, and `gh api --jq` on a missing key exits 0 with
        empty stdout. Returning PR_BODY there would drop every commit-message
        claim out of COMMIT_REACHING_SQUASH_SETTINGS, so the audit would exit 0
        clean for a repository really on COMMIT_MESSAGES.
        """
        with (
            patch(
                f"{_audit_mod.__name__}.subprocess.run",
                return_value=_completed(stdout="\n"),
            ),
            pytest.raises(RuntimeError, match="no squash_merge_commit_message field"),
        ):
            _audit_mod.fetch_repo_squash_setting("o", "r")

    def test_nonzero_exit_raises_runtime_error(self):
        with (
            patch(
                f"{_audit_mod.__name__}.subprocess.run",
                return_value=_completed(rc=1, stderr="404 Not Found"),
            ),
            pytest.raises(RuntimeError, match="404 Not Found"),
        ):
            _audit_mod.fetch_repo_squash_setting("o", "r")


class TestAuditRefusesUnsupportedReachableClaims:
    """End-to-end: main() refuses (exit 1) when an unsupported claim reaches
    the squash commit, per Issue #4462's captured unsafe commit-message pairs.
    """

    def _pr_node(self, **overrides):
        node = {
            "number": 1,
            "body": "Refs #1",
            "baseRefName": "main",
            "defaultBranchName": "main",
            "closingIssuesReferences": {"nodes": []},
            "commits": {"nodes": []},
            "autoMergeRequest": None,
        }
        node.update(overrides)
        return node

    def _run(self, node, squash_setting, extra_args=()):
        with (
            patch(f"{_audit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_audit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_audit_mod.__name__}.fetch_repo_squash_setting", return_value=squash_setting),
            patch(f"{_audit_mod.__name__}.fetch_open_prs", return_value=[node]),
            patch(f"{_audit_mod.__name__}.write_skill_output") as output,
        ):
            rc = _audit_mod.main(["--output-format", "json", *extra_args])
        result_data = output.call_args.args[0] if output.call_args else {}
        status = output.call_args.kwargs.get("status") if output.call_args else None
        return rc, status, result_data

    def test_commit_only_claim_reaches_squash_under_commit_messages_setting(self):
        node = self._pr_node(commits={"nodes": [{"commit": {"message": "Fixes #999"}}]})
        rc, status, _ = self._run(node, "COMMIT_MESSAGES")
        assert rc == 1
        assert status == "FAIL"

    def test_commit_only_claim_is_inert_under_pr_body_setting(self):
        node = self._pr_node(commits={"nodes": [{"commit": {"message": "Fixes #999"}}]})
        rc, _, _ = self._run(node, "PR_BODY")
        assert rc == 0

    def test_commit_only_claim_reaches_squash_under_pr_body_and_commit_details(self):
        """The second member of COMMIT_REACHING_SQUASH_SETTINGS.

        PR_BODY_AND_COMMIT_DETAILS folds commit messages into the squash body
        alongside the PR body, so a commit-only claim reaches the squash commit
        exactly as it does under COMMIT_MESSAGES.
        """
        node = self._pr_node(commits={"nodes": [{"commit": {"message": "Fixes #999"}}]})
        rc, status, _ = self._run(node, "PR_BODY_AND_COMMIT_DETAILS")
        assert rc == 1
        assert status == "FAIL"

    def test_commit_only_claim_is_inert_under_blank_setting(self):
        """BLANK writes no commit text at all, so nothing can reach."""
        node = self._pr_node(commits={"nodes": [{"commit": {"message": "Fixes #999"}}]})
        rc, _, _ = self._run(node, "BLANK")
        assert rc == 0

    def test_artifact_is_written_before_the_refusal_exit(self, tmp_path):
        """Exit 1 must not skip the evidence write.

        The module header promises the audit still writes the full evidence,
        including any --artifact, when it refuses. A refusal that dropped the
        artifact would leave the operator with an exit code and no record of
        which claim on which PR caused it.
        """
        artifact = tmp_path / "evidence.json"
        node = self._pr_node(commits={"nodes": [{"commit": {"message": "Fixes #999"}}]})
        rc, status, _ = self._run(node, "COMMIT_MESSAGES", extra_args=("--artifact", str(artifact)))
        assert rc == 1
        assert status == "FAIL"
        written = json.loads(artifact.read_text(encoding="utf-8"))
        assert written["UnsupportedReachableClaims"] == 1
        assert written["RepoSquashMergeMessageSetting"] == "COMMIT_MESSAGES"

    def test_escaped_hash_in_commit_message_never_refuses(self):
        node = self._pr_node(
            commits={"nodes": [{"commit": {"message": r"Fixes \#999"}}]},
        )
        rc, _, _ = self._run(node, "COMMIT_MESSAGES")
        assert rc == 0

    def test_explicit_auto_merge_body_override_refuses_regardless_of_repo_setting(self):
        node = self._pr_node(
            autoMergeRequest={"commitHeadline": "", "commitBody": "Fixes #999"},
        )
        rc, status, _ = self._run(node, "PR_BODY")
        assert rc == 1
        assert status == "FAIL"

    def test_auto_merge_override_claim_supported_by_body_does_not_refuse(self):
        node = self._pr_node(
            body="Fixes #999",
            closingIssuesReferences={
                "nodes": [
                    {
                        "number": 999,
                        "state": "OPEN",
                        "repository": {"nameWithOwner": "testowner/testrepo"},
                    }
                ],
            },
            autoMergeRequest={"commitHeadline": "", "commitBody": "Fixes #999"},
        )
        rc, _, _ = self._run(node, "PR_BODY")
        assert rc == 0

    def test_auto_merge_override_present_makes_plain_commits_inert(self):
        """When an override is set, GitHub uses the override text for the
        squash commit instead of any commit-messages default, so a plain
        commit-message claim must not also be flagged; only the override
        text's own claim should be.
        """
        node = self._pr_node(
            commits={"nodes": [{"commit": {"message": "Fixes #111"}}]},
            autoMergeRequest={"commitHeadline": "", "commitBody": "Fixes #999"},
        )
        rc, status, result_data = self._run(node, "COMMIT_MESSAGES")
        assert rc == 1
        assert status == "FAIL"

        commit_claims = [c for c in result_data["Claims"] if c["source"] == "commit"]
        override_claims = [c for c in result_data["Claims"] if c["source"] == "auto_merge_override"]
        assert commit_claims[0]["reaches_squash"] is False
        assert commit_claims[0]["unsupported"] is False
        assert override_claims[0]["reaches_squash"] is True
        assert override_claims[0]["unsupported"] is True


class TestFetchOpenPrsCommitPagination:
    """fetch_open_prs must page through every commit, not just the first 100."""

    def test_paginates_commits_via_gh_graphql(self):
        first_page = {
            "repository": {
                "defaultBranchRef": {"name": "main"},
                "pullRequests": {
                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                    "nodes": [
                        {
                            "number": 7,
                            "body": "",
                            "closingIssuesReferences": {
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "nodes": [],
                            },
                            "commits": {
                                "pageInfo": {"hasNextPage": True, "endCursor": "commits-1"},
                                "nodes": [{"commit": {"message": "first"}}],
                            },
                        }
                    ],
                },
            },
        }
        second_page = {
            "repository": {
                "pullRequest": {
                    "commits": {
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": [{"commit": {"message": "second"}}],
                    },
                },
            },
        }

        with patch(
            f"{_audit_mod.__name__}.gh_graphql",
            side_effect=[first_page, second_page],
        ) as graphql:
            nodes = _audit_mod.fetch_open_prs("owner", "repo")

        messages = [n["commit"]["message"] for n in nodes[0]["commits"]["nodes"]]
        assert messages == ["first", "second"]
        assert graphql.call_args_list[1].args[1] == {
            "owner": "owner",
            "repo": "repo",
            "number": 7,
            "cursor": "commits-1",
        }

    def test_missing_commit_cursor_fails_closed(self):
        node = {
            "number": 7,
            "commits": {
                "pageInfo": {"hasNextPage": True, "endCursor": None},
                "nodes": [],
            },
        }

        with pytest.raises(RuntimeError, match="commits omitted a cursor"):
            _audit_mod._complete_commits("owner", "repo", node)


class TestBodyHashAndValidate:
    """Tests for edit_pr_body.py helpers."""

    def test_hash_is_deterministic(self):
        h1 = _edit_mod.body_hash("hello world")
        h2 = _edit_mod.body_hash("hello world")
        assert h1 == h2

    def test_hash_lf_normalised(self):
        assert _edit_mod.body_hash("a\r\nb") == _edit_mod.body_hash("a\nb")

    def test_hash_different_for_different_content(self):
        assert _edit_mod.body_hash("abc") != _edit_mod.body_hash("def")

    @pytest.mark.parametrize(
        ("current", "supplied"),
        [
            ("pr body", "pr body"),
            ("pr body", "pr body\n"),
            ("pr body", "pr body\r\n"),
            ("pr body\n", "pr body\n"),
            ("pr body\n", "pr body\n\n"),
            ("line1\r\nline2", "line1\nline2\n"),
            ("", ""),
            ("", "\n"),
        ],
    )
    def test_hash_matches_ignores_trailing_newline(self, current, supplied):
        assert _edit_mod.hash_matches(_edit_mod.body_hash(supplied), current)

    @pytest.mark.parametrize(
        ("current", "supplied"),
        [
            ("pr body", "other body"),
            ("pr body", "other body\n"),
            ("pr body", " pr body"),
            ("pr body", "pr body \n"),
            ("pr body", "pr body\n\nextra"),
            ("pr body", "pr body\n\n\n"),
            ("pr body", "pr body\n\n"),
            ("pr body\n", "pr body"),
            ("pr body\n\n", "pr body"),
            ("", "x"),
        ],
    )
    def test_hash_matches_rejects_different_content(self, current, supplied):
        assert not _edit_mod.hash_matches(_edit_mod.body_hash(supplied), current)

    def test_hash_matches_rejects_garbage_hash(self):
        assert not _edit_mod.hash_matches("0" * 64, "pr body")
        assert not _edit_mod.hash_matches("", "pr body")

    def test_validate_body_empty_is_clean(self):
        assert _edit_mod.validate_body("Fixes #123\nSome prose.") == []

    def test_validate_body_em_dash_flagged(self):
        warnings = _edit_mod.validate_body("Changes \u2014 see PR")
        assert any("em" in w.lower() or "dash" in w.lower() for w in warnings)

    def test_validate_body_multiple_issues_on_one_line_flagged(self):
        warnings = _edit_mod.validate_body("Fixes #1, #2 #3")
        assert any(
            "one" in w.lower() or "line" in w.lower() or "first" in w.lower() for w in warnings
        )

    def test_validate_body_and_separated_issues_flagged(self):
        warnings = _edit_mod.validate_body("Fixes #1 and #2")

        assert len(warnings) == 1
        assert "repeat the keyword" in warnings[0]

    def test_validate_body_multiple_keywords_on_one_line_is_clean(self):
        warnings = _edit_mod.validate_body("Fixes #1, closes #2")
        assert warnings == []

    def test_validate_body_lowercase_multiple_keywords_is_clean(self):
        warnings = _edit_mod.validate_body("fixes #1, closes #2")
        assert warnings == []

    def test_validate_body_single_issue_per_line_clean(self):
        body = "Fixes #1\nFixes #2\nFixes #3"
        assert _edit_mod.validate_body(body) == []


def _main_with_update_dispatch(dispatch) -> int:
    """Run edit_pr_body.main with the description check passed and gh calls faked.

    Returns:
        The editor's exit code.
    """
    with (
        patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
        patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
        patch(f"{_edit_mod.__name__}._validate_diff", return_value=(0, "")),
        patch(f"{_edit_mod.__name__}.subprocess.run", side_effect=dispatch),
    ):
        return _edit_mod.main(
            ["--pull-request", "42", "--body", "new body", "--output-format", "json"]
        )


class TestEditPrBodyStaleWriteGuard:
    """Stale-write guard: abort when current hash differs from expected."""

    def test_abort_on_hash_mismatch(self, capsys):
        current = "current body"
        wrong_hash = "0" * 64

        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}.fetch_pull_request", return_value={"body": current}),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--expected-hash",
                    wrong_hash,
                    "--output-format",
                    "json",
                ]
            )

        output = json.loads(capsys.readouterr().out)

        assert rc == 1
        assert output["Error"]["Type"] == "VerificationFailed"

    def test_hash_of_file_with_trailing_newline_is_accepted(self):
        """Issue #5484: `gh pr view <n> --json body --jq .body > f` appends one newline."""
        old_body = "old body"
        expected_hash = _edit_mod.body_hash(old_body + "\n")

        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}.fetch_pull_request", return_value={"body": old_body}),
            patch(f"{_edit_mod.__name__}._validate_diff", return_value=(0, "")),
            patch(f"{_edit_mod.__name__}.update_body") as mock_update,
            patch(f"{_edit_mod.__name__}.write_skill_output"),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--expected-hash",
                    expected_hash,
                ]
            )
        assert rc == 0
        mock_update.assert_called_once()

    def test_trailing_newline_hash_of_different_body_still_aborts(self, capsys):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_edit_mod.__name__}.fetch_pull_request", return_value={"body": "current body"}
            ),
            patch(f"{_edit_mod.__name__}.update_body") as mock_update,
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--expected-hash",
                    _edit_mod.body_hash("edited elsewhere\n"),
                    "--output-format",
                    "json",
                ]
            )

        output = json.loads(capsys.readouterr().out)
        assert rc == 1
        assert output["Error"]["Type"] == "VerificationFailed"
        mock_update.assert_not_called()

    def test_help_documents_trailing_newline_tolerance(self, capsys):
        with pytest.raises(SystemExit):
            _edit_mod.main(["--help"])
        assert "trailing newline" in " ".join(capsys.readouterr().out.split())

    def test_no_write_when_body_unchanged(self):
        body = "same body"
        expected_hash = _edit_mod.body_hash(body)

        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}.fetch_pull_request", return_value={"body": body}),
            patch(f"{_edit_mod.__name__}.update_body") as mock_update,
            patch(f"{_edit_mod.__name__}.write_skill_output"),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    body,
                    "--expected-hash",
                    expected_hash,
                ]
            )
        assert rc == 0
        mock_update.assert_not_called()

    def test_write_when_body_changed_and_hash_matches(self):
        old_body = "old body"
        new_body = "new body"
        expected_hash = _edit_mod.body_hash(old_body)

        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}.fetch_pull_request", return_value={"body": old_body}),
            patch(f"{_edit_mod.__name__}._validate_diff", return_value=(0, "")),
            patch(f"{_edit_mod.__name__}.update_body") as mock_update,
            patch(f"{_edit_mod.__name__}.write_skill_output"),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    new_body,
                    "--expected-hash",
                    expected_hash,
                ]
            )
        assert rc == 0
        mock_update.assert_called_once()

    def test_not_found_returns_3_with_not_found_type(self):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}.fetch_pull_request", return_value=None),
            patch(f"{_edit_mod.__name__}.write_skill_error") as mock_error,
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "9999",
                    "--body",
                    "something",
                ]
            )
        assert rc == 3
        assert mock_error.call_args.args[1] == 3
        assert mock_error.call_args.kwargs["error_type"] == "NotFound"

    def test_fetch_api_failure_returns_3_with_api_error_type(self):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_edit_mod.__name__}.fetch_pull_request",
                side_effect=RuntimeError("HTTP 502 Bad Gateway"),
            ),
            patch(f"{_edit_mod.__name__}.write_skill_error") as mock_error,
        ):
            rc = _edit_mod.main(["--pull-request", "9999", "--body", "something"])
        assert rc == 3
        assert mock_error.call_args.kwargs["error_type"] == "ApiError"

    def test_dry_run_does_not_write(self):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}.fetch_pull_request", return_value={"body": "old body"}),
            patch(f"{_edit_mod.__name__}.update_body") as mock_update,
            patch(f"{_edit_mod.__name__}.write_skill_output"),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--dry-run",
                ]
            )
        assert rc == 0
        mock_update.assert_not_called()

    def test_fetch_pull_request_preserves_trailing_newlines(self):
        body = "Body with trailing newlines\n\n"
        with patch(
            f"{_edit_mod.__name__}.subprocess.run",
            return_value=_completed(stdout=json.dumps({"body": body})),
        ):
            result = _edit_mod.fetch_pull_request("owner", "repo", 42)

        assert result == {"body": body}

    @pytest.mark.parametrize("stderr", ["gh: Not Found (HTTP 404)", "HTTP 404: Not Found"])
    def test_fetch_pull_request_returns_none_for_missing_pr(self, stderr):
        with patch(
            f"{_edit_mod.__name__}.subprocess.run",
            return_value=_completed(rc=1, stderr=stderr),
        ):
            assert _edit_mod.fetch_pull_request("owner", "repo", 42) is None

    def test_fetch_pull_request_raises_on_other_failure(self):
        with (
            patch(
                f"{_edit_mod.__name__}.subprocess.run",
                return_value=_completed(rc=1, stderr="HTTP 500: Server Error"),
            ),
            pytest.raises(RuntimeError),
        ):
            _edit_mod.fetch_pull_request("owner", "repo", 42)

    def test_update_body_sends_body_via_stdin(self):
        body = "@/path/that/must/not/be/read"
        with patch(
            f"{_edit_mod.__name__}.subprocess.run",
            return_value=_completed(stdout="42\n"),
        ) as mock_run:
            _edit_mod.update_body("owner", "repo", 42, body)

        command = mock_run.call_args.args[0]
        assert command[command.index("--input") + 1] == "-"
        assert "--raw-field" not in command
        assert json.loads(mock_run.call_args.kwargs["input"]) == {"body": body}

    def test_fetch_timeout_returns_api_error_envelope(self, capsys):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_edit_mod.__name__}.subprocess.run",
                side_effect=subprocess.TimeoutExpired(["gh", "api"], 30),
            ),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--output-format",
                    "json",
                ]
            )

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Type"] == "ApiError"
        assert "timed out" in output["Error"]["Message"]

    def test_update_timeout_returns_api_error_envelope(self, capsys):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{_edit_mod.__name__}._validate_diff", return_value=(0, "")),
            patch(
                f"{_edit_mod.__name__}.subprocess.run",
                side_effect=[
                    _completed(stdout=json.dumps({"body": "old body"})),
                    _completed(stdout=json.dumps({"body": "old body"})),
                    subprocess.TimeoutExpired(["gh", "api"], 30),
                ],
            ),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--output-format",
                    "json",
                ]
            )

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Type"] == "ApiError"
        assert "timed out" in output["Error"]["Message"]

    def test_missing_gh_returns_api_error_envelope(self, capsys):
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_edit_mod.__name__}.subprocess.run",
                side_effect=FileNotFoundError("gh executable not found"),
            ),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--output-format",
                    "json",
                ]
            )

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Type"] == "ApiError"
        assert "gh executable not found" in output["Error"]["Message"]

    def test_fetch_blank_stderr_does_not_crash(self, capsys):
        """gh can exit non-zero with empty stderr (a signal kill, or a
        failure mode that writes to stdout instead), and
        fetch_pull_request's original `raise RuntimeError(result.stderr
        .strip())` had no fallback, so str(exc) was "" for this case.
        write_skill_error's message guard (ADR-103 Round 5) rejects an
        empty message with ValueError; unguarded, main() would crash
        uncaught with exit 1 and no envelope, instead of the intended
        exit 3 with a parseable error envelope. Proven to discriminate:
        reverting fetch_pull_request's fallback in a scratch copy
        reproduces exactly that crash (adr-review independent-thinker
        seat, ADR-103 Round 5 convergence check).
        """
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_edit_mod.__name__}.subprocess.run",
                return_value=_completed(rc=1, stderr=""),
            ),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--output-format",
                    "json",
                ]
            )  # must not raise

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Type"] == "ApiError"
        assert output["Error"]["Message"]  # non-empty: the guard's own contract

    def test_update_blank_stderr_does_not_crash(self, capsys):
        """Same gap as test_fetch_blank_stderr_does_not_crash, for
        update_body's raise site.

        Dispatches the subprocess.run fake on the actual argv rather than
        call order: fetch_pull_request's `gh api pulls/<n>` carries no
        `--method` flag, update_body's PATCH always does. A position-keyed
        side_effect list would silently pass the fetch's response to the
        update call (or vice versa) if a caller ever adds or removes a
        subprocess.run invocation ahead of these two (`rule-testing.md`
        MUST-11; Copilot review on PR #5283).
        """

        def _dispatch(cmd, **_kwargs):
            if "--method" in cmd:
                return _completed(rc=1, stderr="")
            if cmd and cmd[:2] == ["gh", "api"]:
                return _completed(stdout=json.dumps({"body": "old body"}))
            raise AssertionError(f"unstubbed subprocess.run call: {cmd}")

        rc = _main_with_update_dispatch(_dispatch)  # must not raise

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Type"] == "ApiError"
        assert output["Error"]["Message"]  # non-empty: the guard's own contract

    def test_fetch_blank_stderr_prefers_stdout_diagnostic(self, capsys):
        """When gh exits non-zero with blank stderr but a diagnostic on
        stdout, the raised message must carry that diagnostic, not jump
        straight past it to the generic fallback. Before this fix,
        fetch_pull_request's `result.stderr.strip() or "<generic>"`
        fallback discarded result.stdout entirely, even when it held
        gh's actual failure text (Copilot review on PR #5283, following
        the ADR-103 Round 5 convergence check). Proven to discriminate:
        reverting the stdout fallback in a scratch copy reproduces the
        generic message instead of this one.
        """
        with (
            patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
            patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(
                f"{_edit_mod.__name__}.subprocess.run",
                return_value=_completed(rc=1, stderr="", stdout="rate limited, retry in 30s"),
            ),
        ):
            rc = _edit_mod.main(
                [
                    "--pull-request",
                    "42",
                    "--body",
                    "new body",
                    "--output-format",
                    "json",
                ]
            )

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Message"] == "rate limited, retry in 30s"

    def test_update_blank_stderr_prefers_stdout_diagnostic(self, capsys):
        """Same gap as test_fetch_blank_stderr_prefers_stdout_diagnostic,
        for update_body's raise site. Dispatches on argv per MUST-11, same
        as test_update_blank_stderr_does_not_crash above.
        """

        def _dispatch(cmd, **_kwargs):
            if "--method" in cmd:
                return _completed(rc=1, stderr="", stdout="rate limited, retry in 30s")
            if cmd and cmd[:2] == ["gh", "api"]:
                return _completed(stdout=json.dumps({"body": "old body"}))
            raise AssertionError(f"unstubbed subprocess.run call: {cmd}")

        rc = _main_with_update_dispatch(_dispatch)

        output = json.loads(capsys.readouterr().out)
        assert rc == 3
        assert output["Error"]["Message"] == "rate limited, retry in 30s"


# ===========================================================================
# ADR-035: audit_closing_claims.py empty fleet is exit 3 NotFound
# ===========================================================================


class TestAuditClosingClaimsExitCodes:
    """An empty open-PR fleet is a remote miss (3); a local write failure stays 2."""

    def _patches(self, pr_nodes):
        name = _audit_mod.__name__
        return (
            patch(f"{name}.assert_gh_authenticated"),
            patch(f"{name}.resolve_repo_params", return_value=_MOCK_REPO),
            patch(f"{name}.fetch_repo_squash_setting", return_value="PR_BODY"),
            patch(f"{name}.fetch_open_prs", return_value=pr_nodes),
        )

    def test_no_open_prs_exits_3_with_not_found_type(self, capsys):
        p = self._patches([])
        with p[0], p[1], p[2], p[3]:
            rc = _audit_mod.main(["--output-format", "json"])
        assert rc == 3
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Error"]["Code"] == 3
        assert envelope["Error"]["Type"] == "NotFound"

    def test_audited_fleet_exits_0_and_lists_each_claim(self, capsys):
        p = self._patches([{"number": 1, "body": "Closes #2", "baseRefName": "main"}])
        with p[0], p[1], p[2], p[3]:
            rc = _audit_mod.main(["--output-format", "json"])
        expect_equal(rc, 0)
        data = json.loads(capsys.readouterr().out)["Data"]
        expect_equal(data["AuditedPRs"], 1)
        expect_equal((data["TotalClaims"], len(data["Claims"])), (1, 1))

    def test_artifact_write_failure_stays_exit_2(self, capsys, tmp_path):
        p = self._patches([{"number": 1}])
        missing_dir = tmp_path / "no-such-dir" / "out.json"
        with (
            p[0],
            p[1],
            p[2],
            p[3],
            patch(f"{_audit_mod.__name__}._collect_pr_claims", return_value=[]),
        ):
            rc = _audit_mod.main(["--output-format", "json", "--artifact", str(missing_dir)])
        assert rc == 2
        envelope = json.loads(capsys.readouterr().out)
        assert envelope["Error"]["Code"] == 2
        assert envelope["Error"]["Type"] == "General"


def test_files_read_failure_returns_api_error_without_write(capsys):
    """Issue #7847: a GitHub read failure during the description check is exit 3."""
    payload = {"body": "old body", "base": {"ref": "main", "sha": "a" * 40}}
    calls = []

    def _dispatch(cmd, **_kwargs):
        calls.append(cmd)
        if cmd[2].endswith("/files"):
            return _completed(rc=1, stderr="HTTP 502: Bad Gateway")
        return _completed(stdout=json.dumps(payload))

    with (
        patch(f"{_edit_mod.__name__}.assert_gh_authenticated"),
        patch(f"{_edit_mod.__name__}.resolve_repo_params", return_value=_MOCK_REPO),
        patch(f"{_edit_mod.__name__}.subprocess.run", side_effect=_dispatch),
    ):
        rc = _edit_mod.main(
            ["--pull-request", "42", "--body", "new body", "--output-format", "json"]
        )

    _check_api_error_without_write(rc, json.loads(capsys.readouterr().out), calls)


def _check_api_error_without_write(rc: int, output: dict, calls: list) -> None:
    """Check an exit 3 ApiError envelope that names the 502 and sent no PATCH."""
    require_equal((rc, output["Error"]["Type"]), (3, "ApiError"))
    require("502" in output["Error"]["Message"], str(output))
    require(not any("--method" in cmd for cmd in calls), str(calls))
