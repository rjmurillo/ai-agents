# GitHub Skill API Reference

Reference documentation for the GitHub skill. For usage, see `../SKILL.md`.

## Exit Codes

| Code | Meaning | Claude Action |
|------|---------|---------------|
| 0 | Success | Parse JSON output |
| 1 | Logic error | Read the error; some scripts give 1 a documented meaning |
| 2 | Config or usage error | Fix the arguments, a local file path, or the environment |
| 3 | External error, including a PR, issue, or milestone that does not exist | If the script prints an envelope, read `Error.Type`: `NotFound` means the object or result is absent, so fix the input and do not retry; `ApiError` or `Timeout` may be transient. Scripts that print only to stderr carry no type; read the message |
| 4 | gh CLI not authenticated | Run `gh auth login` |
| 100 | Not mergeable (`merge_pr.py`, script-specific) | PR has conflicts or checks failing |

## API Endpoints Used

| Script | Endpoint |
|--------|----------|
| `get_pr_context.py` | `gh pr view --json ...` |
| `get_pr_review_comments.py` | `repos/{owner}/{repo}/pulls/{pr}/comments` |
| `get_pr_review_threads.py` | GraphQL: `repository.pullRequest.reviewThreads` |
| `get_pr_reviewers.py` | Multiple: pulls/comments, issues/comments, pr view |
| `new_pr_review_comment.py` | `repos/{owner}/{repo}/pulls/{pr}` (head SHA), then POST `repos/{owner}/{repo}/pulls/{pr}/comments` with `commit_id`, `path`, `line`, `side` |
| `post_pr_comment_reply.py` | `repos/{owner}/{repo}/pulls/{pr}/comments` (with in_reply_to) |
| `resolve_pr_review_thread.py` | GraphQL: `resolveReviewThread` mutation |
| `close_pr.py` | `gh pr close` |
| `reopen_pr.py` | `gh pr reopen` |
| `merge_pr.py` | `gh pr merge` |
| `Get-IssueContext` | `gh issue view --json ...` |
| `Set-IssueLabels` | `repos/{owner}/{repo}/labels`, `gh issue edit --add-label` |
| `Set-IssueMilestone` | `gh issue edit --milestone` |
| `Post-IssueComment` | `repos/{owner}/{repo}/issues/{issue}/comments` |
| `Add-CommentReaction` | `repos/{owner}/{repo}/pulls/comments/{id}/reactions` or `issues/comments/{id}/reactions` |
| `Invoke-CopilotAssignment` | `repos/{owner}/{repo}/issues/{issue}/comments`, `gh issue edit --add-assignee` |

## JSON Output Shapes of the `pr/` Scripts

The `pr/` scripts do not share one JSON shape. Find the script's row before you
write a `jq` filter or read a field. Do not copy a path from a sibling script.

- **Payload** is where the fields live. `.Data` means the script prints the
  envelope `{Success, Data, Error, Metadata}`, so a field is `.Data.<key>`. `.`
  means the script prints one flat object, so a field is `.<key>`.
- **Payload keys** are the keys of one successful run, in print order. A run mode
  with its own shape has its own row. A few keys break the script's main key
  case; copy each key as the row spells it.
- **List items** are the keys of one entry in a list of objects. If the row does
  not name a list, print one entry before you read its fields.
- Other flags, a dry run, or a skipped write can add or drop keys. No single key
  marks a dry run: it is `dryRun`, `dry_run`, `DryRun`, or `action: "dry-run"`.
- `pr_evidence_rules.py` and `run_completion_gate.py` print JSON only with
  `--json`. For the other flags, read the script's `--help`.

A wrong path does not fail. `jq` prints `null` or nothing, and an empty result
can look like "no failures". Make the filter fail when the key is absent:

```bash
jq -e 'if has("threads") then [.threads[].thread_id] else error("no threads key") end'
```

The exit code and the JSON are separate facts:

- A gate script can exit nonzero with a normal payload. `get_pr_checks.py` exits
  1 for a failed check and 7 for an incomplete check set, with `Success: true`.
- An error envelope has `Success: false` and the cause in `Error`. Two flat
  scripts also print it when the PR does not exist: `test_pr_merged.py` and
  `test_pr_merge_ready.py`.
- Any script can fail with a message on stderr and no JSON, for example when
  `gh` is not authenticated.

| Script | Payload | Key case | Payload keys | List items |
|--------|---------|----------|--------------|------------|
| `add_pr_review_thread_reply.py` | `.Data` | snake_case | `action`, `success`, `reply_posted`, `thread_id`, `comment_id`, `comment_node_id`, `html_url`, `created_at`, `author`, `thread_resolved`, `resolve_action`, `resolve_reason` | none |
| `audit_closing_claims.py` | `.Data` | PascalCase | `Success`, `Owner`, `Repo`, `RepoSquashMergeMessageSetting`, `AuditedPRs`, `TotalClaims`, `UnsupportedReachableClaims`, `Claims` | `Claims[]`: `pr_number`, `claim_text`, `target_number`, `target_owner`, `target_repo`, `target_state`, `base_branch`, `context_class`, `github_will_close`, `source`, `reaches_squash`, `unsupported` |
| `check_pr_live_state.py` | `.Data` | snake_case | `success`, `pull_request`, `owner`, `repo`, `state`, `merged`, `is_draft`, `closed`, `head_ref`, `head_sha`, `head_repo`, `base_ref`, `base_sha`, `superseded_by_base`, `action`, `reason` | none |
| `check_pr_round_cap.py` | `.Data` | snake_case | `pull_request`, `owner`, `repo`, `round`, `max_rounds`, `elapsed_hours`, `max_hours`, `first_seen`, `action`, `reason`, `escalation_posted`, `reset_reason`, `orphaned_commits`, `orphaned_warning` | none |
| `check_review_thread_resolution_shas.py` | `.` | snake_case | `success`, `failure_reason`, `pull_request`, `owner`, `repo`, `head_sha`, `thread_count`, `resolved_thread_count`, `sha_reference_count`, `reachable_count`, `unreachable_count`, `invalid_count`, `ambiguous_count`, `git_error_count`, `fetched_pages_complete`, `references`, `raw_scan_comments` | `references[]`: `thread_id`, `path`, `line`, `comment_id`, `comment_database_id`, `comment_author`, `comment_created_at`, `sha`, `reachable`, `status`, `detail`, `text_mode`; `raw_scan_comments[]`: `thread_id`, `comment_id`, `text_mode` |
| `check_suppressed_review_findings.py` | `.` | snake_case | `success`, `pull_request`, `owner`, `repo`, `head_sha`, `review_count`, `suppressed_review_count`, `suppressed_count`, `active_suppressed_count`, `stale_suppressed_count`, `unknown_suppressed_count`, `dispositioned_suppressed_count`, `undispositioned_suppressed_count`, `rejected_dispositions`, `parsed_finding_count`, `fetched_pages_complete`, `count_mismatches`, `reviews`, `findings` | `reviews[]`: `id`, `node_id`, `author`, `state`, `commit_id`, `active_state`, `submitted_at`, `url`, `declared_count`, `parsed_count`; `findings[]`: `path`, `line`, `text`, `finding_index`, `review_id`, `review_node_id`, `review_author`, `review_commit_id`, `review_active_state`, `review_submitted_at`, `review_url`, `disposition` |
| `close_pr.py` | `.` | snake_case | `success`, `number`, `state`, `action`, `message` | none |
| `detect_copilot_followup_pr.py` | `.` | snake_case | `found`, `followUpPRs`, `announcement`, `analysis`, `recommendation`, `message` | none |
| `detect_copilot_followup_pr.py` with a follow-up found | `.` | snake_case | `found`, `originalPRNumber`, `followUpPRs`, `announcement`, `analysis`, `recommendation`, `timestamp` | `analysis[]`: `followUpPRNumber`, `headBranch`, `baseBranch`, `createdAt`, `author`, `category`, `similarity`, `reason`, `recommendation`; raw GitHub records in `followUpPRs[]` |
| `detect_stale_bot_review.py` | `.Data` | snake_case | `pull_request`, `owner`, `repo`, `head_sha`, `verdict`, `bots`, `reasons`, `human_changes_requested`, `handoff` | `bots[]`: `login`, `review_id`, `commit_id`, `url`, `action`, `rereview_trigger` |
| `detect_stale_pr_comments.py` | `.` | PascalCase | `Success`, `Owner`, `Repo`, `PullRequest`, `TotalComments`, `StaleComments`, `OutdatedComments`, `ActiveComments`, `Comments` | `Comments[]`: `ThreadId`, `Path`, `Line`, `Author`, `IsBot`, `IsStale`, `IsOutdated`, `Reason` |
| `dismiss_code_scanning_alert.py` | `.Data` | snake_case | `hostname`, `repository`, `alert_number`, `outcome`, `state`, `dismissed_reason` | none |
| `dismiss_pr_review.py` | `.Data` | snake_case | `Success`, `pull_request`, `review_id`, `review_commit`, `head_sha`, `review_on_current_head`, `unresolved_threads`, `action`, `dismissal_message`, `audit` | none |
| `edit_pr_body.py` | `.Data` | snake_case | `Success`, `pull_request`, `action`, `previous_hash`, `new_hash`, `warnings` | none |
| `edit_pr_title.py` | `.Data` | snake_case | `Success`, `pull_request`, `action`, `previous_title`, `new_title`, `warnings` | none |
| `get_pr_check_logs.py` | `.Data` | PascalCase | `Owner`, `Repo`, `PullRequest`, `CheckNames`, `FailingChecks`, `CheckLogs` | `CheckLogs[]`: `Name`, `DetailsUrl`, `State`, `Conclusion`, `RunId`, `JobId`, `FailedSteps`, `LogSource`, `LogScope`, `LogScopeReason`, `Snippets`, `TotalLogLines` |
| `get_pr_check_logs.py` with `--run-id` | `.Data` | PascalCase | `Owner`, `Repo`, `PullRequest`, `RunId`, `RunStatus`, `RunConclusion`, `CheckNames`, `FailingChecks`, `CheckLogs` | `CheckLogs[]`: `Name`, `DetailsUrl`, `State`, `Conclusion`, `RunId`, `JobId`, `FailedSteps`, `LogSource`, `LogScope`, `LogScopeReason`, `Snippets`, `TotalLogLines` |
| `get_pr_checks.py` | `.Data` | PascalCase | `Success`, `Number`, `Owner`, `Repo`, `BaseBranch`, `AllState`, `OverallState`, `RequiredState`, `MergeState`, `MergeStateStatus`, `MergeRefUsable`, `MergeStateWarning`, `HasChecks`, `DataSource`, `Checks`, `FailedCount`, `PendingCount`, `PassedCount`, `AllPassing`, `ChecksIncomplete`, `PendingRequiredChecks`, `FailedRequiredChecks`, `MissingRequiredChecks`, `MissingRequiredQueued`, `HeadCommittedAt`, `HeadPushedAt` | `Checks[]`: `Name`, `State`, `Conclusion`, `DetailsUrl`, `IsRequired` |
| `get_pr_code_scanning_alerts.py` | `.Data` | snake_case | `outcome`, `analyzed_head_sha`, `analysis_ids`, `status_line`, `alerts`, `attached_omitted`, `other_by_file`, `other_files_omitted`, `other_total`, `counts`, `pull_request` | `alerts[]`: `rule_id`, `path`, `line` |
| `get_pr_code_scanning_alerts.py` with a stale analysis | `.Data` | snake_case | `outcome`, `analyzed_head_sha`, `reviewing`, `status_line`, `pull_request` | none |
| `get_pr_code_scanning_alerts.py` with no analysis | `.Data` | snake_case | `outcome`, `status_line`, `pull_request` | none |
| `get_pr_comments_by_reviewer.py` | `.` | snake_case | `success`, `owner`, `repo`, `prs_processed`, `total_reviewers`, `total_comments`, `reviewers` | `reviewers[]`: `login`, `user_type`, `total_comments`, `review_comments`, `issue_comments`, `prs`, `comments`, `aliases`, `actor_ids` |
| `get_pr_context.py` | `.Data` | snake_case | `number`, `title`, `body`, `state`, `is_draft`, `author`, `author_is_bot`, `head_branch`, `head_sha`, `head_repo`, `head_repo_name`, `head_repo_owner`, `base_branch`, `base_sha`, `labels`, `commits`, `additions`, `deletions`, `changed_files`, `mergeable`, `merge_state_status`, `status_checks`, `status_check_total_count`, `review_thread_total_count`, `review_thread_returned_count`, `review_thread_unresolved_count`, `review_thread_counts_complete`, `auto_merge`, `auto_merge_method`, `reviews`, `review_decision`, `review_counts`, `merged`, `merged_by`, `created_at`, `updated_at`, `diff`, `files`, `owner`, `repo`, `context_fetch_failures` | raw GitHub records in `status_checks[]` and `reviews[]` |
| `get_pr_review_comments.py` | `.` | PascalCase | `Success`, `PullRequest`, `Owner`, `Repo`, `TotalComments`, `ReviewCommentCount`, `IssueCommentCount`, `TopLevelCount`, `ReplyCount`, `StaleCount`, `DomainCounts`, `AuthorSummary`, `Comments` | `AuthorSummary[]`: `Author`, `Count`; `Comments[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount`; `--only-unaddressed` adds `LifecycleState` |
| `get_pr_review_comments.py` with `--group-by-domain` | `.` | PascalCase | `Security`, `Bug`, `Style`, `Summary`, `General`, `TotalComments`, `DomainCounts`, `StaleCount` | `Security[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount` |
| `get_pr_review_comments.py` with `--group-by-reviewer-priority` | `.` | PascalCase | `P0`, `P1`, `P2`, `Unknown`, `TotalComments`, `ReviewerPriorityCounts`, `StaleCount` | `P0[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount`; `P1[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount` |
| `get_pr_review_threads.py` | `.Data` | PascalCase | `PullRequest`, `Owner`, `Repo`, `TotalThreads`, `ResolvedCount`, `UnresolvedCount`, `PaginationTruncated`, `Threads` | `Threads[]`: `thread_id`, `is_resolved`, `is_outdated`, `path`, `line`, `start_line`, `diff_side`, `comment_count`, `first_comment_id`, `first_comment_author`, `first_comment_body`, `first_comment_created_at`, `comments` |
| `get_pr_reviewers.py` | `.` | snake_case | `success`, `pull_request`, `pr_author`, `pr_author_id`, `pr_author_observed`, `pr_author_canonical`, `total_reviewers`, `bot_count`, `human_count`, `reviewers` | `reviewers[]`: `login`, `type`, `is_bot`, `review_comments`, `issue_comments`, `aliases`, `actor_ids`, `total_comments` |
| `get_pr_reviews.py` | `.Data` | snake_case | `pull_request`, `owner`, `repo`, `count`, `reviews` | `reviews[]`: `id`, `node_id`, `author`, `aliases`, `author_id`, `author_type`, `author_observed`, `author_canonical`, `state`, `body`, `submittedAt`, `url`, `commit_id` |
| `get_pull_requests.py` | `.Data` | PascalCase | `PullRequests` | `PullRequests[]`: `number`, `title`, `head`, `base`, `state` |
| `get_thread_by_id.py` | `.` | snake_case | `success`, `thread_id`, `is_resolved`, `is_outdated`, `path`, `line`, `start_line`, `diff_side`, `comment_count`, `comments` | `comments[]`: `id`, `node_id`, `author`, `body`, `created_at`, `updated_at`, `is_minimized`, `minimized_reason` |
| `get_thread_conversation_history.py` | `.` | PascalCase | `Success`, `ThreadId`, `IsResolved`, `IsOutdated`, `Path`, `Line`, `StartLine`, `DiffSide`, `TotalComments`, `ReturnedComments`, `MinimizedExcluded`, `Comments` | `Comments[]`: `Sequence`, `Id`, `NodeId`, `Author`, `Body`, `CreatedAt`, `UpdatedAt`, `IsMinimized`, `MinimizedReason`, `ReplyToId` |
| `get_unaddressed_comments.py` | `.Data` | PascalCase | `PullRequest`, `Owner`, `Repo`, `TotalCount`, `LifecycleStateCounts`, `DiscussionSubStateCounts`, `DomainCounts`, `AuthorSummary`, `Comments` | `AuthorSummary[]`: `Author`, `Count`; `Comments[]`: `Id`, `Author`, `AuthorType`, `Path`, `Line`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `HtmlUrl`, `InReplyToId`, `IsReply`, `LifecycleState`, `DiscussionSubState`, `EyesCount`, `ReplyCount`, `IsThreadResolved`, `NeedsAction` |
| `get_unresolved_review_threads.py` | `.` | snake_case | `success`, `pull_request`, `owner`, `repo`, `unresolved_count`, `fetched_pages_complete`, `api_error`, `threads` | `threads[]`: `thread_id`, `is_resolved`, `is_outdated`, `path`, `line`, `start_line`, `diff_side`, `comment_count`, `first_comment_id`, `first_comment_author`, `first_comment_body`, `first_comment_created_at`, `comments` |
| `merge_pr.py` | `.Data` | snake_case | `pull_request`, `number`, `state`, `action`, `strategy`, `branch_deleted`, `message`, `recovered`, `readback`, `audit` | none |
| `merge_pr.py` on a merged PR | `.Data` | snake_case | `pull_request`, `number`, `state`, `action`, `message`, `audit` | none |
| `new_pr_review_comment.py` | `.Data` | snake_case | `comment_id`, `html_url`, `pull_request`, `path`, `line`, `side`, `commit_id`, `created_at` | none |
| `post_pr_comment_reply.py` | `.` | snake_case | `success`, `comment_id`, `html_url`, `pull_request`, `in_reply_to`, `created_at` | none |
| `pr_evidence_rules.py` | `.` | snake_case | `base`, `scoped_docs_read`, `rules` | `rules[]`: `text`, `places` |
| `reopen_pr.py` | `.Data` | snake_case | `pull_request`, `state`, `action`, `message` | none |
| `rerun_failed_jobs.py` | `.Data` | snake_case | `reason`, `pull_request`, `run_id`, `reruns`, `refused`, `failed`, `not_attempted_run_ids`, `head_sha`, `skipped_other_pr_run_ids`, `skipped_in_progress`, `skipped_cancelled` | `reruns[]`: `run_id`, `name`, `status`, `conclusion`, `html_url`, `action`; `skipped_in_progress[]`: `run_id`, `name`, `status`, `conclusion`, `html_url` |
| `rerun_failed_jobs.py` with `--run-id` | `.Data` | snake_case | `reason`, `pull_request`, `run_id`, `reruns`, `refused`, `failed`, `not_attempted_run_ids`, `run_status`, `skipped_in_progress`, `skipped_cancelled` | `reruns[]`: `run_id`, `name`, `status`, `conclusion`, `html_url`, `action` |
| `resolve_pr_review_thread.py` | `.Data` | snake_case | `action`, `reason`, `resolved`, `skipped`, `failed`, `total_unresolved`, `results` | `results[]`: `thread_id`, `comment_id`, `author`, `action`, `reason` |
| `resolve_pr_review_thread.py` with `--thread-id` | `.Data` | snake_case | `action`, `reason`, `thread_id`, `success` | none |
| `run_completion_gate.py` | `.` | snake_case | `pull_request`, `all_passed`, `verdict`, `unknown_criteria`, `config_trust`, `command_trust`, `criteria` | `criteria[]`: `name`, `passed`, `reason`, `command`, `exit_code`, `parsed`, `stdout_json`, `stdout`, `stderr`, `status` |
| `run_completion_gate.py` with `--verify-config-only` | `.` | snake_case | `verified`, `config_trust`, `command_trust`, `trusted_ref`, `checked_files`, `active_harness`, `unverifiable_command_tokens`, `blocking_unverifiable_command_tokens`, `skipped_external_files`, `skipped_untracked_files` | none |
| `set_pr_auto_merge.py` | `.` | PascalCase | `Success`, `Action`, `PullRequest`, `AutoMergeEnabled`, `MergeMethod`, `EnabledAt` | none |
| `set_pr_auto_merge.py` with `--disable` | `.` | PascalCase | `Success`, `Action`, `PullRequest`, `AutoMergeEnabled` | none |
| `set_pr_ready.py` | `.Data` | snake_case | `pull_request`, `expected_head_sha`, `action`, `is_draft`, `head_sha`, `message` | none |
| `test_pr_merge_ready.py` | `.` | PascalCase | `Success`, `ScriptCommit`, `CanMerge`, `PullRequest`, `Owner`, `Repo`, `State`, `IsDraft`, `Mergeable`, `MergeStateStatus`, `HeadSha`, `BaseRef`, `DefaultBranch`, `StaleDirtySuspected`, `UnresolvedThreads`, `TotalThreads`, `FailedRequiredChecks`, `PendingRequiredChecks`, `FailedNonRequiredChecks`, `UndisposedNonRequiredFailures`, `PendingNonRequiredChecks`, `PassedChecks`, `CIPassing`, `IncludeNonRequired`, `fetched_pages_complete`, `RulesetLookupFailed`, `Reasons`, `Tier` | none |
| `test_pr_merged.py` | `.` | snake_case | `success`, `pull_request`, `owner`, `repo`, `state`, `merged`, `merged_at`, `merged_by`, `head_ref`, `head_sha`, `head_repo`, `merge_commit_sha` | none |
| `triage_red_check.py` | `.Data` | PascalCase | `CheckName`, `Branch`, `Owner`, `Repo`, `PullRequest`, `Verdict`, `Guidance`, `Reason`, `EvidenceUrl`, `EvidenceRunId`, `EvidenceCommit`, `EvidenceCommitDate`, `CommitsExamined`, `AmbiguousDefinitions`, `MatchedRows` | `MatchedRows[]`: `Name`, `Type`, `Status`, `Conclusion`, `DetailsUrl`, `WorkflowRunId`, `WorkflowRunAttempt` |
| `unresolve_pr_review_thread.py` | `.` | PascalCase | `TotalResolved`, `Unresolved`, `Failed`, `Success` | none |
| `unresolve_pr_review_thread.py` with `--thread-id` | `.` | PascalCase | `Success`, `ThreadId`, `Action` | none |
| `update_pr_branch.py` | `.Data` | snake_case | `pull_request`, `expected_head_sha`, `action`, `already_up_to_date`, `old_head_sha`, `new_head_sha`, `behind_by`, `precheck`, `message` | none |
| `validate_pr_description.py` | `.` | PascalCase | `Success`, `EffectiveSuccess`, `FailOnViolation`, `WarningsAreFatal`, `WarningCount`, `ErrorCount`, `Validations`, `Warnings`, `Errors` | none |
| `wait_for_unresolved_zero.py` | `.` | snake_case | `success`, `settled`, `pull_request`, `observations`, `reason` | `observations[]`: `timestamp`, `unresolved_count`, `fetched_pages_complete`, `underlying_exit_code` |
| `why_pr_blocked.py` | `.Data` | PascalCase | `Number`, `Owner`, `Repo`, `BaseBranch`, `RulesBranch`, `MergeStateStatus`, `OverallState`, `MissingRequired`, `QueuedRequired`, `AbsentRequired`, `HeadCommittedAt`, `FailingRequired`, `PendingRequired`, `IndeterminateRequired`, `BlockingRuns`, `UnresolvedThreads`, `HasBlocker`, `RulesetContextsAvailable`, `ReviewDecision`, `ChangesRequestedBlocking` | none |

These scripts print text and no JSON: `invoke_pr_comment_processing.py`,
`new_pr.py`, and `prepare_pr_body.py`.

Rules for a new script or a changed field:

- A new `pr/` script prints the envelope through `write_skill_output` and
  `write_skill_error`, and uses snake_case for every key inside `Data`.
- Do not rename or move a field of an existing script. Other skills parse it.
  To replace a field, print the old and the new key together, move each reader
  to the new key, and remove the old key in a later change.
- Change the script's row in the same change that adds or removes a key.

## `get_pr_context.py` Output Fields

The `Data` object returned by `get_pr_context.py` includes these fields.

| Field | Type | Source (`gh pr view --json`) | Notes |
|-------|------|------------------------------|-------|
| `number` | int | `number` | PR number |
| `title` | string | `title` | PR title |
| `body` | string | `body` | PR description |
| `state` | string | `state` | `OPEN`, `CLOSED`, or `MERGED` |
| `author` | string \| null | `author.login` | Login of the PR author |
| `head_branch` | string | `headRefName` | Source branch name |
| `head_sha` | string \| null | `headRefOid` | Head commit SHA. Use as the expected remote SHA for force-push and push safety checks: compare the local branch ref against this before any push. `null` if the API omits `headRefOid` or returns it as `null`. |
| `base_branch` | string | `baseRefName` | Target branch name |
| `labels` | list[string] | `labels[].name` | Label names |
| `commits` | int | `len(commits)` | Number of commits |
| `additions` | int | `additions` | Lines added |
| `deletions` | int | `deletions` | Lines removed |
| `changed_files` | int | `changedFiles` | Files changed |
| `mergeable` | string | `mergeable` | `MERGEABLE`, `CONFLICTING`, or `UNKNOWN` |
| `status_checks` | list[object] | `statusCheckRollup` | Raw `CheckRun` and `StatusContext` records. Empty when the rollup is `null`. |
| `status_check_total_count` | int | `len(statusCheckRollup)` | Number of returned status checks. |
| `review_thread_total_count` | int | GraphQL `reviewThreads.totalCount` | Total review threads reported by GitHub. |
| `review_thread_returned_count` | int | GraphQL `reviewThreads.nodes` | Review-thread nodes returned across all pages. |
| `review_thread_unresolved_count` | int | GraphQL `reviewThreads.nodes[].isResolved` | Unresolved threads among returned nodes. |
| `review_thread_counts_complete` | bool | Derived | Whether returned thread count equals GitHub's total count. |
| `merged` | bool | `bool(mergedAt)` | Whether the PR is merged |
| `merged_by` | string \| null | `mergedBy.login` | Who merged the PR |
| `created_at` | string | `createdAt` | ISO 8601 timestamp |
| `updated_at` | string | `updatedAt` | ISO 8601 timestamp |
| `diff` | string \| null | `gh pr diff` | Populated only with `--include-diff` |
| `files` | list[string] \| null | `gh pr diff --name-only` | Populated only with `--include-changed-files` |
| `owner` | string | (resolved) | Repository owner |
| `repo` | string | (resolved) | Repository name |

## `test_pr_merged.py` Output Fields

The script prints one flat JSON object. Branch on `merged`, not the exit code.

| Field | Type | Source (GraphQL) | Description |
|-------|------|------------------|-------------|
| `success` | bool | (constant) | `true` when the query answered |
| `pull_request` | int | (argument) | PR number queried |
| `owner` | string | (resolved) | Repository owner |
| `repo` | string | (resolved) | Repository name |
| `state` | string \| null | `state` | `OPEN`, `CLOSED`, or `MERGED` |
| `merged` | bool | `merged` | Whether the PR is merged |
| `merged_at` | string \| null | `mergedAt` | ISO 8601 merge time |
| `merged_by` | string \| null | `mergedBy.login` | Who merged the PR |
| `head_ref` | string \| null | `headRefName` | Source branch name |
| `head_sha` | string \| null | `headRefOid` | Head commit SHA |
| `merge_commit_sha` | string \| null | `mergeCommit.oid` | Merge commit SHA. `null` until the PR merges |

Post-merge cleanup in `pr-autofix` reads `head_ref`, `head_sha`, and
`merge_commit_sha` to find and remove the PR worktree.

## Shared Module Functions

All scripts import `modules/GitHubCore.psm1`:

| Function | Purpose |
|----------|---------|
| `Get-RepoInfo` | Infer owner/repo from git remote |
| `Resolve-RepoParams` | Resolve or error on owner/repo |
| `Test-GhAuthenticated` | Check gh CLI auth status |
| `Assert-GhAuthenticated` | Exit if not authenticated |
| `Write-ErrorAndExit` | Consistent error handling |
| `Invoke-GhApiPaginated` | Fetch all pages from API |
| `Get-IssueComments` | Fetch all comments for an issue |
| `Update-IssueComment` | Update an existing comment |
| `New-IssueComment` | Create a new issue comment |
| `Get-TrustedSourceComments` | Filter comments by trusted users |
| `Get-PriorityEmoji` | P0-P3 to emoji mapping |
| `Get-ReactionEmoji` | Reaction type to emoji |
| `Test-GitHubNameValid` | Validate owner/repo names (CWE-78 prevention) |
| `Test-SafeFilePath` | Prevent path traversal (CWE-22 prevention) |
| `Assert-ValidBodyFile` | Validate BodyFile parameter |

## Body and Comment Files

One rule covers every github skill script that reads `--body-file` or `--comment-file`: `post_issue_comment.py`, `new_issue.py`, `close_issue.py`, `reopen_issue.py`, `close_pr.py`, `edit_issue_body.py`, `edit_issue_comment.py`, `post_pr_comment_reply.py`, `add_pr_review_thread_reply.py`, `new_pr_review_comment.py`, `new_pr.py`, and `edit_pr_body.py`.

Relative paths resolve differently per script, so pass an absolute path. `close_issue.py` resolves against `GITHUB_WORKSPACE` when set, else the checkout that holds the script. `reopen_issue.py` resolves against `GITHUB_WORKSPACE` when set, else the git root of the working directory. `new_pr.py` and `edit_pr_body.py` resolve against the repo root. Every other script resolves against the working directory. That base only resolves the path and is not an extra root. The file must resolve under the repo root, a temp directory (`TMPDIR`, the system temp dir, `/tmp`, `/private/tmp`), or the git dir; `new_pr.py` and `edit_pr_body.py` refuse the git dir (see below). Outside a repository there is no repo root, and the working directory is never a root. A path under `/proc`, `/sys` or `/dev` exits 2 under every root. Files below `/dev/shm` are exempt from that rule, so they pass only when `/dev/shm` is the temp directory, such as with `TMPDIR=/dev/shm`. Any other path exits 2, including a symlink that points out of those roots. A session scratchpad under `/tmp` passes, so write the body there and pass the path. Do not inline it with `--comment "$(cat file)"`.

The rule lives in `github_core.validation.is_allowed_body_file_path`. `assert_valid_body_file` wraps it for scripts that exit directly. `close_issue.py`, `reopen_issue.py` and `new_issue.py` call the predicate so they keep their JSON error envelope. Every script listed above then reads the file with `read_body_file_text` (issue #6919). `new_pr.py` loads `github_core` by path because it runs under `python3 -I`. `new_pr.py` and `edit_pr_body.py` also refuse a body that still holds the `<!-- replace with PR body -->` line.

`read_body_file_text` resolves the parent directory once and leaves the file name unresolved. It opens the file by walking down from the filesystem root, one directory at a time, with `O_NOFOLLOW` on every step and `O_NONBLOCK` on the file. A symlinked file, a parent swapped for a symlink after the check, and a FIFO all fail. The checks then run on the opened objects:

- A regular file with one hard link, owned by you, and not world-writable.
- At most 65536 characters, GitHub's body limit. A larger file is refused before the API call.
- A `pr-body-*.md` file from `--prepare-body-file` must be mode 600.
- Below a temp root, every directory down to the file must be owned by you with no group or other write bit. The walk starts at the broadest root, so a `TMPDIR` inside `/tmp` is checked too.
- Below the repo root or the git dir, every directory down to the file must belong to you or to root. One that anyone can write needs the sticky bit. Group write is allowed there, since umask 002 leaves repo directories at mode 775. For a linked worktree's git dir the walk starts at the common git dir. The clone root above it is not checked: whoever can write there can already replace `.git`. A checkout another user owns is refused, even when you run as root. ACLs are not read, only mode bits.
- A group-writable file, such as mode 664 from umask 002, passes only inside a directory only you can enter (mode 700). Every directory between that one and the file must be yours and refuse other writers. The session scratchpad qualifies. Otherwise run `chmod 600` on the file.
- No dotfile and no dot directory at any depth below the root, so `.env`, `service/.env` and `.git/config` all fail. The scratch directory that `--prepare-body-file` uses is the one exception.
- A temp root that others can write, such as `/tmp`, needs the sticky bit and must belong to root or to you.
- No component that NTFS could read as another name: one with `:` (a stream), `~` and a digit (an 8.3 short name such as `GIT~1`), or a trailing dot or space. This applies on every platform. On Windows the checks run again on the real name of the opened file. Windows also refuses any junction or other reparse point on the path, so a OneDrive Files On-Demand file is refused; copy the body to a local folder first.
- `new_pr.py` and `edit_pr_body.py` refuse the git dir and the common git dir, even though the general rule above lists the git dir. Every other script listed above keeps the documented git-dir reply flow: they accept a linked worktree's own git dir (`.git/worktrees/<name>/`). They refuse its `config` and `config.worktree` files and a primary clone's `.git`.

`edit_issue_body.py` sends the checked text to `gh` on stdin, so `gh` never reopens the path. Keep body files in a private directory such as the session scratchpad.

These readers differ on purpose:

- `new_pr.py --prepare-body-file` still allocates a unique, random file name in the repo's scratch directory, which passes the rule. Use it when several sessions share one scratch directory: a fixed name such as `body.md` lets one session publish another's text, and the rule does not prevent that (owner decision D14, 2026-10-24, issue #6667).
- `validate_pr_description.py` only reads the file and posts nothing, so it has no containment check.
- `new_validated_pr.py` (the repo-level PR wrapper, not a skill script) reads the source body path with no containment check, then copies it into the allocated scratch file that `new_pr.py` reads.
- CI-only scripts in the workflow scripts directory are outside the rule. Its own `post_issue_comment.py` reads any `--body-file`; workflows (`investigation-claim-backstop.yml`, `pr-validation.yml`) supply the path.

## Troubleshooting

### "Could not infer repository info"

Run from within a git repository, or provide `-Owner` and `-Repo` explicitly.

### "gh CLI not authenticated"

Run `gh auth login` and authenticate with GitHub.

### Comment with `-Marker` already exists

The script skips the post and exits 0. This is idempotency working correctly.

### "Milestone not found"

The milestone must already exist in the repository. Create it via GitHub UI or `gh api`.

### "PR is not mergeable"

Check for merge conflicts or failing required checks. Use `get_pr_context.py` to see `Mergeable` status.

## update_pr_branch.py details

- The script merges the base branch into the PR head through the GitHub update-branch API. It does not rebase.
- Exit 0 with `already_up_to_date: true` means the head already contains the base.
- With `--wait`, the wait ends only when compare shows the PR is not behind. A timeout exits 3.
- Exit 1 with `reason: head_moved` means the head differs from `--expected-head-sha`.

## Blocked PR diagnosis

`mergeable_state` and `mergeStateStatus: blocked` are cached and frequently stale. `why_pr_blocked.py` decomposes a blocked state into required checks, review threads, merge conflicts, and a review requesting changes. It counts `CHANGES_REQUESTED` only when the base branch has a `pull_request` ruleset rule. It reports `ReviewDecision` and `ChangesRequestedBlocking` either way. It does not read classic branch protection or the required-approving-review count. So `REVIEW_REQUIRED` is reported but never counted.

- GitHub's "A conversation must be resolved before this pull request can be merged" message means unresolved review threads: resolve them with `resolve_pr_review_thread.py`.
- `RulesetContextsAvailable` false means the rules were not read, so `ChangesRequestedBlocking` false is then unknown, not a verdict.
- The review is judged against the PR base branch only. `RulesBranch` is the branch whose rules were read: the PR base branch by default, the `--base-branch` value when you pass one, or an empty string when no rules were read. `ChangesRequestedBlocking` false is a verdict only when `RulesBranch` equals `BaseBranch`.
- When `--base-branch` names another branch, its rules supply the required checks only. `ChangesRequestedBlocking` stays false because the review rule is unknown. If the decision is `CHANGES_REQUESTED`, the summary names the branch that was read and says the review rule is unknown.
- If the script reports no cause and the PR is still blocked, compare `ReviewDecision` with the branch's required approvals from `get_branch_protection.py`. For a bot review, run `detect_stale_bot_review.py`. It reports a dismissal handoff for a human and never dismisses.

## rerun_failed_jobs.py details

Reruns failed Actions jobs through `POST .../actions/runs/{id}/rerun-failed-jobs` and `POST .../actions/jobs/{id}/rerun`. Use `--pull-request N` (open PR; failed runs for the head SHA) or `--run-id ID` (add `--job-id` for one job, which must belong to that run).

PR mode keeps the newest run per workflow and event, so a superseded run is not rerun. It drops runs whose `pull_requests` list is non-empty and lacks this PR (two branches can share a commit) and lists their ids in `skipped_other_pr_run_ids`; a run with no PR link, such as a fork PR run, is kept. It never reruns a `cancelled` run by run, in either mode: it lists them in `skipped_cancelled`, because GitHub's docs do not say whether `rerun-failed-jobs` covers cancelled jobs. An explicit `--job-id` reruns that job whatever the run conclusion, and `skipped_cancelled` is then empty. `timed_out` and `startup_failure` count as failed. Branch on `Data.reason`, not `Error.Type`.

| Exit | `Data.reason` | Meaning |
|------|---------------|---------|
| 0 | `rerun_requested`, `no_failed_runs` | Reruns requested, or nothing failed. Runs still in progress are listed in `skipped_in_progress` |
| 1 | `run_in_progress`, `pr_not_open`, `job_run_mismatch` | Only in-progress runs, a PR that is not open, or a job from another run |
| 2 | `invalid_params` | Bad arguments (ADR-035 usage error; argparse type errors print usage with no envelope) |
| 3 | `not_found`, `pagination_incomplete`, `api_error`, `timeout`, `rate_limited` | The PR, run, or job was not found on a read, the run list had a gap, or a call failed. After a POST timeout the outcome is unknown |
| 4 | `auth` | Credential or permission fault, including a permission 403 on a POST |
| 100 | `cannot_be_retried` | GitHub refused. Do not retry. The fallbacks are in `Data.fallbacks` and on stderr |

Pass `--output-format json` to read the envelope; the default `auto` prints a summary line only. Every envelope from the rerun step (exit 0, 3, 4, 100) lists `reruns`, `refused`, `failed`, `not_attempted_run_ids`, `skipped_in_progress`, `skipped_cancelled`, and (PR mode) `skipped_other_pr_run_ids`, so a failure never hides what was already requested. When an auth or rate-limit fault stops the batch, the run that hit it is in `failed` with `stopped_batch: true`. Early exits (1, 2, and 3 before any POST) carry `reason` only. The preflight auth check allows a session where GraphQL is blocked but REST works.

On exit 100, merge the PR base branch into the branch cleanly if it has moved (the pre-push marker gate allows a clean merge of its base ref: `origin/main` by default, `--base-ref` otherwise), or ask a human. Never push an empty commit: it invalidates the SHA-bound review marker.

## new_pr_review_comment.py

Starts a new review thread on a diff line. Use `post_pr_comment_reply.py` to reply to an existing thread.

- `--side RIGHT` (default) targets added or unchanged lines. `--side LEFT` targets removed lines.
- `--line` is the file line number on that side, and it must fall inside the PR diff.
- The script reads the PR head commit and sends it as `commit_id`, so the comment anchors to the current head.
- `body`, `path`, `commit_id`, and `side` go out as raw `-f` fields. Only `line` is a typed `-F` field. Do not switch `body` to `-F`, because a body that starts with `@` would then be read as a file.
- Output uses the standard skill envelope. Pass `--output-format json` to force JSON.
- Exit 0: created. `Data` carries `comment_id`, `html_url`, `pull_request`, `path`, `line`, `side`, `commit_id`, `created_at`.
- On an API failure, `Error.Code` is the exit code and `Error.Type` names the cause. `Data` echoes the PR, path, line, and side.
- Argument and body errors happen before any API call. They print plain text to stderr and exit 2.
- Exit 2: the body is invalid, or the API returned 400 or 422 (line or path not in the diff).
- Exit 3 with `Error.Type` `NotFound`: the PR does not exist.
- A `--body-file` that is empty, unreadable, or not UTF-8 also exits 2. The literal backslash-n check applies to an inline `--body` only.
- Exit 2 also covers a session whose network policy refuses GitHub.
- Exit 3: another API failure, a quota refusal, or a timeout.
- A timeout on the POST can still create the comment. Before retrying after exit 3, run `get_pr_review_comments.py` and look for the body, or a retry can post a duplicate thread.
- Exit 4: not authenticated, or the token cannot write to the PR.

## Skills Applied

| Skill ID | Description | Script |
|----------|-------------|--------|
| Skill-PR-001 | Enumerate all reviewers before triaging | `get_pr_reviewers.py` |
| Skill-PR-004 | Use `in_reply_to` for thread replies | `post_pr_comment_reply.py` |

## Related

- **Skill**: `pr` - Full PR comment handling workflow
- **Module**: `.github/scripts/AIReviewCommon.psm1` - Simple wrappers for workflows
- **Memory**: `usage-mandatory` - Enforcement rules for using skills
