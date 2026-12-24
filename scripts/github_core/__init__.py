"""GitHub Core module: shared helpers for GitHub CLI operations.

NOTE: Plugin-distributed copies are generated from this canonical
``scripts/`` tree. Do not hand-edit the generated copies; edit this
file and regenerate.
"""

from __future__ import annotations

from scripts.github_core.actions_output import write_github_output, write_step_summary
from scripts.github_core.api import (
    DEFAULT_RATE_THRESHOLDS,
    FetchStatus,
    GhAuthResult,
    GhAuthStatus,
    IssueNotFoundError,
    RateLimitResult,
    RateLimitStatus,
    RepoInfo,
    assert_gh_authenticated,
    check_gh_auth,
    check_workflow_rate_limit,
    classify_gh_failure_response,
    classify_gh_failure_text,
    count_unresolved_threads,
    create_issue_comment,
    describe_gh_auth_failure,
    error_and_exit,
    filter_unresolved_threads,
    get_all_prs_with_comments,
    get_issue_comments,
    get_repo_info,
    get_trusted_source_comments,
    get_unresolved_review_threads,
    gh_api_paginated,
    gh_graphql,
    is_gh_authenticated,
    query_or_not_found,
    resolve_repo_params,
    safe_log_str,
    sanitize_failure_detail,
    transform_review_thread,
    update_issue_comment,
)
from scripts.github_core.bot_config import (
    get_bot_authors,
    get_bot_authors_config,
    is_bot,
)
from scripts.github_core.environment import env_timeout_seconds
from scripts.github_core.formatting import (
    get_priority_emoji,
    get_reaction_emoji,
)
from scripts.github_core.gh_client import GhCliClient
from scripts.github_core.not_found import is_pr_not_found
from scripts.github_core.output import (
    STANDARD_FAILURE_EXIT_CODES,
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)
from scripts.github_core.protocol import GitHubClient
from scripts.github_core.repo import (
    REPO_ROOT_GIT_FAILED,
    REPO_ROOT_NOT_A_REPO,
    REPO_ROOT_OK,
    get_repo_root,
    resolve_repo_root,
)
from scripts.github_core.validation import (
    assert_valid_body_file,
    escaped_newline_body_error,
    inline_body_error,
    is_allowed_body_file_path,
    is_github_name_valid,
    is_safe_file_path,
    read_body_file_text,
    resolved_body_error,
)

__all__ = [
    "STANDARD_FAILURE_EXIT_CODES",
    "add_output_format_arg",
    "DEFAULT_RATE_THRESHOLDS",
    "FetchStatus",
    "GhAuthResult",
    "GhAuthStatus",
    "GhCliClient",
    "GitHubClient",
    "RateLimitResult",
    "RateLimitStatus",
    "RepoInfo",
    "assert_gh_authenticated",
    "assert_valid_body_file",
    "check_gh_auth",
    "check_workflow_rate_limit",
    "classify_gh_failure_response",
    "classify_gh_failure_text",
    "count_unresolved_threads",
    "create_issue_comment",
    "describe_gh_auth_failure",
    "error_and_exit",
    "escaped_newline_body_error",
    "inline_body_error",
    "resolved_body_error",
    "is_allowed_body_file_path",
    "read_body_file_text",
    "filter_unresolved_threads",
    "get_all_prs_with_comments",
    "get_bot_authors",
    "get_bot_authors_config",
    "get_issue_comments",
    "get_output_format",
    "get_priority_emoji",
    "get_reaction_emoji",
    "get_repo_info",
    "REPO_ROOT_GIT_FAILED",
    "REPO_ROOT_NOT_A_REPO",
    "REPO_ROOT_OK",
    "get_repo_root",
    "resolve_repo_root",
    "get_trusted_source_comments",
    "get_unresolved_review_threads",
    "gh_api_paginated",
    "IssueNotFoundError",
    "gh_graphql",
    "query_or_not_found",
    "is_bot",
    "is_gh_authenticated",
    "is_github_name_valid",
    "is_pr_not_found",
    "is_safe_file_path",
    "resolve_repo_params",
    "safe_log_str",
    "sanitize_failure_detail",
    "env_timeout_seconds",
    "write_github_output",
    "write_step_summary",
    "transform_review_thread",
    "update_issue_comment",
    "write_skill_error",
    "write_skill_output",
]
