# JSON Output Shapes of the `pr/` Scripts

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
  marks a dry run: it is `dryRun`, `dry_run`, `DryRun`, `action: "dry-run"`, or
  `outcome: "would_dismiss"` (`dismiss_code_scanning_alert.py`).
- `pr_evidence_rules.py` and `run_completion_gate.py` print JSON only with
  `--json`. For the other flags, read the script's `--help`.

A wrong path does not fail. `jq` prints `null` or nothing, and an empty result
can look like "no failures". Make the filter fail when the key is absent or the
script reports a failure:

```bash
jq -e 'if .success and has("threads") then [.threads[].thread_id] else error("failed or no threads key") end'
```

The exit code and the JSON are separate facts:

- A gate script can exit nonzero with a normal payload. `get_pr_checks.py` exits
  1 for a failed check and 7 for an incomplete check set, with `Success: true`.
- A script can exit 0 after a failed fetch. `get_unresolved_review_threads.py`
  then prints `success: false`, the cause in `api_error`, and a partial or empty
  `threads`.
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
| `check_review_thread_resolution_shas.py` | `.` | snake_case | `success`, `failure_reason`, `pull_request`, `owner`, `repo`, `head_sha`, `thread_count`, `resolved_thread_count`, `sha_reference_count`, `reachable_count`, `change_absent_count`, `fix_unknown_count`, `unreachable_count`, `invalid_count`, `ambiguous_count`, `git_error_count`, `fetched_pages_complete`, `references`, `raw_scan_comments` | `references[]`: `thread_id`, `path`, `line`, `comment_id`, `comment_database_id`, `comment_author`, `comment_created_at`, `sha`, `reachable`, `status`, `detail`, `fix_evidence`, `fix_detail`, `text_mode`; `raw_scan_comments[]`: `thread_id`, `comment_id`, `text_mode` |
| `check_suppressed_review_findings.py` | `.` | snake_case | `success`, `pull_request`, `owner`, `repo`, `head_sha`, `review_count`, `suppressed_review_count`, `suppressed_count`, `active_suppressed_count`, `stale_suppressed_count`, `unknown_suppressed_count`, `dispositioned_suppressed_count`, `undispositioned_suppressed_count`, `rejected_dispositions`, `parsed_finding_count`, `fetched_pages_complete`, `count_mismatches`, `reviews`, `findings` | `reviews[]`: `id`, `node_id`, `author`, `state`, `commit_id`, `active_state`, `submitted_at`, `url`, `declared_count`, `parsed_count`; `findings[]`: `path`, `line`, `text`, `finding_index`, `review_id`, `review_node_id`, `review_author`, `review_commit_id`, `review_active_state`, `review_submitted_at`, `review_url`, `disposition` |
| `close_pr.py` | `.` | snake_case | `success`, `number`, `state`, `action`, `message` | none |
| `detect_copilot_followup_pr.py` | `.` | camelCase | `found`, `followUpPRs`, `announcement`, `analysis`, `recommendation`, `message` | none |
| `detect_copilot_followup_pr.py` with a follow-up found | `.` | camelCase | `found`, `originalPRNumber`, `followUpPRs`, `announcement`, `analysis`, `recommendation`, `timestamp` | `analysis[]`: `followUpPRNumber`, `headBranch`, `baseBranch`, `createdAt`, `author`, `category`, `similarity`, `reason`, `recommendation`; raw GitHub records in `followUpPRs[]` |
| `detect_stale_bot_review.py` | `.Data` | snake_case | `pull_request`, `owner`, `repo`, `head_sha`, `verdict`, `bots`, `reasons`, `human_changes_requested`, `handoff` | `bots[]`: `login`, `review_id`, `commit_id`, `url`, `action`, `rereview_trigger`, `capped_findings` |
| `detect_stale_pr_comments.py` | `.` | PascalCase | `Success`, `Owner`, `Repo`, `PullRequest`, `TotalComments`, `StaleComments`, `OutdatedComments`, `ActiveComments`, `Comments` | `Comments[]`: `ThreadId`, `Path`, `Line`, `Author`, `IsBot`, `IsStale`, `IsOutdated`, `Reason` |
| `dismiss_code_scanning_alert.py` | `.Data` | snake_case | `hostname`, `repository`, `alert_number`, `outcome`, `state`, `dismissed_reason` | none |
| `dismiss_pr_review.py` | `.Data` | snake_case | `Success`, `pull_request`, `review_id`, `review_commit`, `head_sha`, `review_on_current_head`, `unresolved_threads`, `action`, `dismissal_message`, `audit` | none |
| `edit_pr_body.py` | `.Data` | snake_case | `Success`, `pull_request`, `action`, `previous_hash`, `new_hash`, `warnings` | none |
| `edit_pr_title.py` | `.Data` | snake_case | `Success`, `pull_request`, `action`, `previous_title`, `new_title`, `warnings` | none |
| `get_pr_check_logs.py` | `.Data` | PascalCase | `Owner`, `Repo`, `PullRequest`, `CheckNames`, `FailingChecks`, `CheckLogs` | `CheckLogs[]`: `Name`, `DetailsUrl`, `State`, `Conclusion`, `RunId`, `JobId`, `FailedSteps`, `LogSource`, `LogScope`, `LogScopeReason`, `Snippets`, `TotalLogLines` |
| `get_pr_check_logs.py` with `--run-id` | `.Data` | PascalCase | `Owner`, `Repo`, `PullRequest`, `RunId`, `RunAttempt`, `RunStatus`, `RunConclusion`, `CheckNames`, `FailingChecks`, `CheckLogs` | `CheckLogs[]`: `Name`, `DetailsUrl`, `State`, `Conclusion`, `RunId`, `JobId`, `FailedSteps`, `LogSource`, `LogScope`, `LogScopeReason`, `Snippets`, `TotalLogLines` |
| `get_pr_checks.py` | `.Data` | PascalCase | `Success`, `Number`, `Owner`, `Repo`, `BaseBranch`, `AllState`, `OverallState`, `RequiredState`, `MergeState`, `MergeStateStatus`, `MergeRefUsable`, `MergeStateWarning`, `HasChecks`, `DataSource`, `Checks`, `FailedCount`, `PendingCount`, `PassedCount`, `AllPassing`, `ChecksIncomplete`, `PendingRequiredChecks`, `FailedRequiredChecks`, `MissingRequiredChecks`, `MissingRequiredQueued`, `HeadCommittedAt`, `HeadPushedAt` | `Checks[]`: `Name`, `State`, `Conclusion`, `DetailsUrl`, `IsRequired` |
| `get_pr_code_scanning_alerts.py` | `.Data` | snake_case | `outcome`, `analyzed_head_sha`, `analysis_ids`, `status_line`, `alerts`, `attached_omitted`, `other_by_file`, `other_files_omitted`, `other_total`, `counts`, `pull_request` | `alerts[]`: `rule_id`, `path`, `line` |
| `get_pr_code_scanning_alerts.py` with a stale analysis | `.Data` | snake_case | `outcome`, `analyzed_head_sha`, `reviewing`, `status_line`, `pull_request` | none |
| `get_pr_code_scanning_alerts.py` with no analysis | `.Data` | snake_case | `outcome`, `status_line`, `pull_request` | none |
| `get_pr_comments_by_reviewer.py` | `.` | snake_case | `success`, `owner`, `repo`, `prs_processed`, `total_reviewers`, `total_comments`, `reviewers` | `reviewers[]`: `login`, `user_type`, `total_comments`, `review_comments`, `issue_comments`, `prs`, `comments`, `aliases`, `actor_ids` |
| `get_pr_context.py` | `.Data` | snake_case | `number`, `title`, `body`, `state`, `is_draft`, `author`, `author_is_bot`, `head_branch`, `head_sha`, `head_repo`, `head_repo_name`, `head_repo_owner`, `base_branch`, `base_sha`, `labels`, `commits`, `additions`, `deletions`, `changed_files`, `mergeable`, `merge_state_status`, `status_checks`, `status_check_total_count`, `review_thread_total_count`, `review_thread_returned_count`, `review_thread_unresolved_count`, `review_thread_counts_complete`, `auto_merge`, `auto_merge_method`, `reviews`, `review_decision`, `review_counts`, `merged`, `merged_by`, `created_at`, `updated_at`, `diff`, `files`, `owner`, `repo`, `context_fetch_failures` | raw GitHub records in `status_checks[]` and `reviews[]` |
| `get_pr_review_comments.py` | `.Data` | PascalCase | `Success`, `PullRequest`, `Owner`, `Repo`, `TotalComments`, `ReviewCommentCount`, `IssueCommentCount`, `TopLevelCount`, `ReplyCount`, `StaleCount`, `DomainCounts`, `AuthorSummary`, `Comments` | `AuthorSummary[]`: `Author`, `Count`; `Comments[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount`; `--only-unaddressed` adds `LifecycleState` |
| `get_pr_review_comments.py` with `--group-by-domain` | `.Data` | PascalCase | `Security`, `Bug`, `Style`, `Summary`, `General`, `TotalComments`, `DomainCounts`, `StaleCount` | `Security[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount` |
| `get_pr_review_comments.py` with `--group-by-reviewer-priority` | `.Data` | PascalCase | `P0`, `P1`, `P2`, `Unknown`, `TotalComments`, `ReviewerPriorityCounts`, `StaleCount` | `P0[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount`; `P1[]`: `Id`, `CommentType`, `Author`, `AuthorType`, `Path`, `Line`, `Side`, `Body`, `Domain`, `CreatedAt`, `UpdatedAt`, `InReplyToId`, `IsReply`, `DiffHunk`, `HtmlUrl`, `CommitId`, `Stale`, `StaleReason`, `EyesCount` |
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
| `test_pr_merge_ready.py` | `.` | PascalCase | `Success`, `ScriptCommit`, `CanMerge`, `PullRequest`, `Owner`, `Repo`, `State`, `IsDraft`, `Mergeable`, `MergeStateStatus`, `HeadSha`, `BaseRef`, `DefaultBranch`, `StaleDirtySuspected`, `UnresolvedThreads`, `TotalThreads`, `ResolvedThreadFixes`, `FailedRequiredChecks`, `PendingRequiredChecks`, `FailedNonRequiredChecks`, `UndisposedNonRequiredFailures`, `PendingNonRequiredChecks`, `PassedChecks`, `CIPassing`, `IncludeNonRequired`, `fetched_pages_complete`, `RulesetLookupFailed`, `StaleBaseline`, `BaselineLookupFailed`, `Reasons`, `Tier` | objects in `ResolvedThreadFixes.References[]`: `ThreadId`, `Path`, `Sha`, `Status`, `Detail` |
| `test_pr_merged.py` | `.` | snake_case | `success`, `pull_request`, `owner`, `repo`, `state`, `merged`, `merged_at`, `merged_by`, `head_ref`, `head_sha`, `head_repo`, `merge_commit_sha` | none |
| `triage_red_check.py` | `.Data` | PascalCase | `CheckName`, `Branch`, `Owner`, `Repo`, `PullRequest`, `Verdict`, `Guidance`, `Reason`, `EvidenceUrl`, `EvidenceRunId`, `EvidenceCommit`, `EvidenceCommitDate`, `CommitsExamined`, `AmbiguousDefinitions`, `MatchedRows` | `MatchedRows[]`: `Name`, `Type`, `Status`, `Conclusion`, `DetailsUrl`, `WorkflowRunId`, `WorkflowRunAttempt` |
| `unresolve_pr_review_thread.py` | `.` | PascalCase | `TotalResolved`, `Unresolved`, `Failed`, `Success` | none |
| `unresolve_pr_review_thread.py` with `--thread-id` | `.` | PascalCase | `Success`, `ThreadId`, `Action` | none |
| `update_pr_branch.py` | `.Data` | snake_case | `pull_request`, `expected_head_sha`, `action`, `already_up_to_date`, `old_head_sha`, `new_head_sha`, `behind_by`, `precheck`, `message` | none |
| `validate_pr_description.py` | `.` | PascalCase | `Success`, `EffectiveSuccess`, `FailOnViolation`, `WarningsAreFatal`, `WarningCount`, `ErrorCount`, `Validations`, `Warnings`, `Errors` | none |
| `wait_for_unresolved_zero.py` | `.` | snake_case | `success`, `settled`, `pull_request`, `observations`, `reason` | `observations[]`: `timestamp`, `unresolved_count`, `fetched_pages_complete`, `underlying_exit_code` |
| `why_pr_blocked.py` | `.Data` | PascalCase | `Number`, `Owner`, `Repo`, `BaseBranch`, `RulesBranch`, `MergeStateStatus`, `OverallState`, `MissingRequired`, `QueuedRequired`, `AbsentRequired`, `HeadCommittedAt`, `FailingRequired`, `PendingRequired`, `IndeterminateRequired`, `BlockingRuns`, `UnresolvedThreads`, `HasBlocker`, `RulesetContextsAvailable`, `ReviewDecision`, `ChangesRequestedBlocking`, `ChangesRequestedReviews` | `ChangesRequestedReviews[]`: `Author`, `IsBot`, `ReviewId`, `Commit`, `IsStale` |

These scripts print text and no JSON: `invoke_pr_comment_processing.py` and
`prepare_pr_body.py`. `new_pr.py` prints text unless you pass `--output-format json`.

After a create, `new_pr.py` prints the line `PR: number=<number> url=<url>`. With
`--output-format json` it prints one flat object instead, with the keys `success`,
`exit_code`, `action`, `head`, `base`, `draft`, `number` and `url`. `number` and
`url` are null when `gh` printed no pull request URL.

Rules for a new script or a changed field:

- A new `pr/` script prints the envelope through `write_skill_output` and
  `write_skill_error`, and uses snake_case for every key inside `Data`.
- Do not rename or move a field of an existing script. Other skills parse it.
  To replace a field, print the old and the new key together, move each reader
  to the new key, and remove the old key in a later change.
- Change the script's row in the same change that adds or removes a key.
