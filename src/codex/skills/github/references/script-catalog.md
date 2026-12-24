# Script Catalog

Scripts the `SKILL.md` tables do not carry, plus the full text of rows that
were shortened there. The first eight scripts below sit in the `pr` subdirectory
of the skill's script directory, the last four in `issue`. Run every script with
`python3` and read `--help` first. Mutating scripts take `--dry-run` where the
`SKILL.md` table lists it.

## Additional scripts

| Script | Purpose | Key Parameters |
|--------|---------|----------------|
| `check_pr_live_state.py` | Re-triage probe before acting on a queued PR. Exit 0 safe to act, exit 1 skip (merged, closed, or superseded by main), exit 3 not found (`Error.Type` `NotFound`) or API failure | `--pull-request`, `--skip-fetch`, `--expected-head-sha`, `--expected-base-ref`, `--expected-base-sha` |
| `check_pr_round_cap.py` | Round and wall-clock circuit breaker for the pr-autofix thread loop. Exit 0 under both caps, exit 1 a cap is exceeded | `--pull-request`, `--max-rounds`, `--max-hours`, `--reset`, `--worktree`, `--dry-run` |
| `run_completion_gate.py` | Run the `/pr-review` completion criteria from a config file and print one result per criterion. Exit 0 all pass, exit 1 any fails, exit 3 unverified | `--config`, `--pull-request`, `--json`, `--evidence-path`, `--trusted-ref`, `--verify-config-only` |
| `check_review_thread_resolution_shas.py` | Verify that commits cited in resolved review threads are in the PR head, and report `change-absent` when the cited fix no longer stands there (advisory) | `--pull-request`, `--repo-path` |
| `check_suppressed_review_findings.py` | Report Copilot review findings that GitHub suppressed instead of threading; waive one with a tracked dispositions file | `--pull-request`, `--dispositions-file` |
| `detect_stale_pr_comments.py` | Find review comments on files that no longer exist at the PR head | `--pull-request`, `--bot-only` |
| `get_pr_comments_by_reviewer.py` | Group PR review and issue comments by reviewer login | `--pull-request`, `--include-reviewer`, `--exclude-reviewer`, `--since`, `--until`, `--comment-type` |
| `prepare_pr_body.py` | Create a private PR body file seeded with the repository template and a `## Required evidence` list, and print its path; takes no flags but `--help` | none |
| `pr_evidence_rules.py` | List the proof (logs, test output, dry runs) that the contributor docs on the base branch ask for in a PR description. Exit 0 done, exit 2 base ref missing, exit 3 git failed | `--base`, `--repo-root`, `--json` |
| `check_existing_pr_for_issue.py` | Before opening a PR, check whether an open PR already claims the issue with a closing keyword. Exit 0 safe to proceed, exit 1 an open PR claims it | `--issue` |
| `claim_issue.py` | Self-assign an issue; refuse (exit 1) when another login holds it; warn about pushed branches that name the issue | `--issue`, `--dry-run` |
| `edit_issue_body.py` | Replace an issue body from `--body` or `--body-file` | `--issue`, `--body`, `--body-file` |
| `edit_issue_comment.py` | Replace the whole body of one issue or PR conversation comment by REST id (the `id` from `get_issue_comments.py`; not a review thread comment). The script keeps no copy of the old body, so read the comment first and send the full text. Act only on an id the user named. Failures print on stderr with no JSON envelope. Exit 0 updated, exit 1 invalid parameters, exit 2 config (bad body file, blank, escaped-newline, or oversized body, invalid owner or repo, `gh` timed out on the edit, argument usage error), exit 3 API failure or comment not found, exit 4 not authenticated, `gh` missing, or no permission to edit | `--comment-id`, `--body`, `--body-file`, `--dry-run` |
| `minimize_issue_comment.py` | Minimize one or more issue comments by REST id (act only on ids the user named) with `--reason` (`ABUSE`, `DUPLICATE`, `LOW_QUALITY`, `OFF_TOPIC`, `OUTDATED`, `RESOLVED`, `SPAM`), or expand them with `--restore`. Reports each id and keeps going past a failure. Checks `isMinimized` in the response. Exit 0 all succeeded, exit 1 invalid parameters (no reason, reason with `--restore`, id not positive), exit 2 config (invalid owner or repo, session blocks GraphQL, or a session policy refuses the mutation after the read worked) or argument usage error, exit 3 any id failed (not found, API error, mutation not applied), exit 4 any id failed on authorization or not authenticated (wins over exits 2 and 3). Covers issue and PR conversation comments, not review thread comments | `--comment-id`, `--reason`, `--restore`, `--dry-run` |
| `redact_secrets.py` | Redact secret and PII shapes from text on stdin or `FILE`; writes the result to stdout | `FILE` |
| `get_pr_code_scanning_alerts.py` | Read a PR's CodeQL alerts for `/review` (ADR-041 amendment). GET only, every page, JSON on stdout. `Data.outcome` is CURRENT, STALE, NOT ANALYZED, or SKIPPED. Alerts reduce to rule id, path, line. Exit 0 outcome read, exit 2 usage, exit 3 SKIPPED (request or paging failed), exit 4 SKIPPED (auth or not found) | `--pull-request`, `--head-sha`, `--tree-state`, `--changed-file`, `--changed-files-from` |
| `dismiss_code_scanning_alert.py` | A maintainer records an evidence-backed dismissal of one repository alert. Run `--dry-run` first. The script reads the alert before updating it, verifies GitHub's response, and treats an identical dismissal as a no-op. Exit 0 success, 1 invalid input or alert state, 2 usage or configuration, 3 API or verification failure, 4 auth or permission | `--owner`, `--repo`, `--alert-number`, `--reason`, `--comment`, `--dry-run` |

## Full text of shortened rows

### `audit_closing_claims.py`

Fleet audit of open-PR closing claims: extracts closing keywords from PR bodies, commit messages, and auto-merge overrides; classifies body (Markdown) and commit/override (plain-text) context; flags a claim unsupported when it can reach the squash commit without a matching active body claim (exit 1). Needs a token with administration read (GitHub hides `squash_merge_commit_message` otherwise); without it the audit exits 3 instead of reporting a clean fleet.

Parameters: `--state open`, `--artifact`, `--resume-from`, `--output-format {json,human,auto}`

### `close_issue.py`

Close with an optional comment. `--verify-claims` aborts with exit 1 on a cited commit or PR the remote disproves, and separately with exit 3 or 4 on one it could not check.

`--duplicate-of <issue>` (`123`, `#123`, or `owner/repo#123`) closes the issue as a duplicate and makes GitHub record which issue it duplicates. A comment alone records no link. It replaces `--reason`; passing both exits 2. On an issue that is already closed it sets or changes the link (`action: marked_duplicate`). When the link is already there it leaves it alone (`already_closed`) and still posts a missing comment. The result carries `duplicateOf`, `previousDuplicateOf`, and `previousReason`. The script reads the link back and exits 3 when GitHub did not record it. The issue itself or a pull request as the target exits 1; a missing issue exits 3.

Parameters: `--issue`, `--reason`, `--duplicate-of`, `--comment`, `--verify-claims`, `--dry-run`

### `get_pr_checks.py`

CI check status. Under `--wait` it re-reads checks every 10 seconds, or sooner when `gh event listen` (gh 2.105.0 or later, GitHub Event Streams access) reports a finished check suite or a push. Without event access it sleeps the 10 seconds; output and exit codes are the same. `AI_AGENTS_PR_EVENT_LISTEN=0` forces the sleep. Falls back to REST on a GraphQL rate limit and reports the source in `DataSource`. REST `--required-only` with no ruleset exits 3.

Parameters: `--pull-request`, `--wait`, `--timeout-seconds` (keep at or below 570 with `--wait`; it warns above), `--missing-grace-seconds`, `--required-only`, `--output-format {json,human,auto}`

### `get_pr_check_logs.py`

`--run-id` reads the failed jobs of the latest attempt. A rerun hides an earlier
failure, so name the attempt to read its log. Attempt 1 is the original run:

```text
get_pr_check_logs.py --run-id <id> --attempt 1 --check-name "<job name>" --tail-lines 500
```

A rerun gives every job a new ID, so a job ID belongs to one attempt. `--job-id`
needs no `--attempt`; a pair that disagrees exits 1. An unknown attempt exits 3
(`Error.Type` `NotFound`). `RunAttempt` in the output names the attempt read.
`--tail-lines` adds `Tail`, the last lines of each log, beside `Snippets`. Use it
when a long test summary does not fit the snippets. It works in every mode. Like
the snippets, it leaves out the job and step prefix and the `env:` variables. When
only the whole-run log was readable, `Tail` holds that job's lines only, and
`LogScopeReason` says when there are none. A check that is not a job keeps the
tail of the run.
The script reads failed jobs only: a named job that passed has no log here.

### `manage_squash_merge_message.py`

Read or update the `squash_merge_commit_message` repository setting with an expected-current-value guard; reports a real before/after re-read. Needs a token with administration read: GitHub omits merge settings for anyone else, and the script exits 3 rather than assuming a value.

Parameters: `--set`, `--expected-current`, `--dry-run`, `--output-format {json,human,auto}`

### `why_pr_blocked.py`

Diagnose a `mergeable_state`/`mergeStateStatus: blocked` PR: decomposes it into missing/failing/pending required checks, unresolved review threads, merge conflicts, or an enforced review requesting changes, and says explicitly when none of those hold (the field can be stale).

Parameters: `--pull-request`, `--base-branch`, `--output-format {json,human,auto}`

### `triage_red_check.py`

CI-failure triage step 1: is a failing PR check also red on main's latest run? Exit 0 green on main, exit 1 red on main (EvidenceUrl cites the main run), exit 3 cannot determine (never reported as green).

Parameters: `--check-name`, `--branch`, `--history-depth`, `--pull-request`

## Previewing a change with `--dry-run`

Each script below runs its reads and validation as a real run does, then
reports the planned change and writes nothing. The result carries
`dryRun: true` (or `DryRun`/`dry_run` where the script already used that key)
and a `would_*` action. A refusal fails the same way under `--dry-run`, with
the same exit code.

The marker means the run was a preview, so it is present even when nothing
needs to change. A dry run on such a target reports the same no-op action as a
real run (`action: none` for a merged PR or a PR already up to date, `NoChange`
for auto-merge that is already off, `already_closed` for a closed issue) and
adds the marker. Read the action to learn whether a change would happen.

| Script | Action reported | Note |
|--------|-----------------|------|
| `close_issue.py` | `would_close`, `would_mark_duplicate` | `--verify-claims` still runs and can still refuse; `would_mark_duplicate` is `--duplicate-of` on a closed issue |
| `new_issue.py` | `would_create` | no label, issue, or milestone write |
| `edit_issue_body.py` | `would_update` | reads the issue first; a missing or hidden issue exits 3, as the edit would |
| `edit_issue_comment.py` | `would_update` | reads the comment first; a missing comment exits 3 and a read refused with a credential or permission message exits 4; a bare HTTP 403 or a rate limit on the read exits 3. It does not check edit permission |
| `minimize_issue_comment.py` | `would_minimize`, `would_restore` | reads each comment first; a missing comment reports `not_found` and exits 3, a read refused with a credential or permission message exits 4 (a bare HTTP 403 or a rate limit exits 3); runs no mutation. It does not check minimize permission |
| `set_issue_labels.py` | `would_set_labels` | reads the issue and label existence (a missing issue exits 3); lists `wouldCreate`, `wouldApply`, `wouldRemove` (including the stale `priority:*` label a new priority replaces) |
| `set_issue_assignee.py` | `would_assign` | reads the issue first; a missing issue exits 3 |
| `close_pr.py` | `would_close` | reports `wouldComment` and `commentDuplicate`, reads existing comments, and posts nothing; a real run skips an identical closing comment already posted by the same author (any bot when `GET /user` is denied), reports `commentPosted`, `commentSkipped`, and `existingCommentId`, and exits 3 leaving the PR open when the comment lookup or post fails |
| `new_pr.py` | text line `Dry run: would create PR` | runs the pre-creation validations; writes no audit log; exits 2 with `--prepare-body-file` |
| `new_pr_review_comment.py` | `would_post` | reads the PR head commit and every review comment; `would_skip` (reason `duplicate`) when the same author already posted the same body at the path, line, and side |
| `post_pr_comment_reply.py` | `would_post` | reads the PR or comment first (exit 3 if missing, or if the comment is on another PR); names the endpoint and body length; `would_skip` (reason `duplicate`) when the same author already posted the same body in the thread or PR conversation |
| `add_pr_review_thread_reply.py` | `would_post` | reads the thread and applies the `--pull-request` and `--expected-*` guards as a real run does; `would_skip` when a real run skips (not found, resolved, another PR), exit 1 when the PR identity moved; with `--resolve` also reports `resolve_action: would_resolve`; posts, resolves, and disarms auto-merge nothing |
| `resolve_pr_review_thread.py` | `would_resolve`, `would_skip` | reads the thread state as a real run does (`would_skip` for not found, already resolved, wrong PR); `--pull-request` pages every thread, exits 3 if a page cannot be read, and lists a per-thread `would_resolve` or `would_skip` |
| `set_pr_auto_merge.py` | `WouldEnable`, `WouldDisable`, `NoChange` | enabling on a closed or merged PR exits 3, as a real run does |
| `unresolve_pr_review_thread.py` | `would_unresolve` | `--thread-id` reads the thread and exits 1 when it is not found; `--all` lists the thread ids, reading every page and failing if a page cannot be read |
| `update_pr_branch.py` | `would_update` | |
| `set_pr_ready.py` | `would_mark_ready`, `would_convert_to_draft`, `none` | reads state, draft flag, and head; a closed or merged PR exits 1, a head that differs from `--expected-head-sha` exits 1, as a real run does |
| `invoke_pr_comment_processing.py` | `[dry-run]` lines | classifies every comment; posts no reaction or reply; does not check that a comment id exists |
| `check_pr_round_cap.py` | the usual verdict plus `dryRun` | records no round: no state marker, no escalation note, and `--worktree` fetches no git objects (a missing head reports as unverified) |
| `merge_pr.py` | `would_merge` | stops after the pre-merge refusals and before any merge call; the audit record says `dry run; no merge call`. Branch protection and stack readiness are evaluated by GitHub at merge time, so a dry run is not a merge-ready verdict |

`unresolve_pr_review_thread.py --pull-request N` now requires `--all`, as the
`SKILL.md` row already says. Without it the script exits 2.

## dismiss_pr_review.py

Dismiss a stale `CHANGES_REQUESTED` review. Verifies the review exists and is
in `CHANGES_REQUESTED` state, counts unresolved review threads through one
GraphQL query and refuses while any remain, requires `--message`, and reports
whether the review is on the current head. `--skip-thread-check` is the
audit-recorded escape for GraphQL-refused sessions, and using it means the
human verified thread resolution another way (the GitHub UI) first; the
escape records that bypass in the audit output, it does not replace the
check. The execution path the
`detect_stale_bot_review.py` handoff points a human at; detection never
dismisses, this script never detects.

Parameters: `--pull-request`, `--review-id`, `--message` (all required),
`--skip-thread-check`, `--dry-run`, `--owner`, `--repo`.

Exit 0 dismissed or no-op (already dismissed); 1 wrong state or unresolved
threads; 2 blank message; 3 review not found (`Error.Type` `NotFound`) or API
failure, including a thread check that could not run; 4 auth.

## edit_pr_title.py

Edit a PR title with a stale-write guard. A squash merge uses the title as
the commit subject, so the edit is a merge-message fix. Warns when the title
does not parse as a conventional commit. `--expected-title` aborts when
the title read before the write differs from it. The check narrows the
concurrent-edit race but cannot close it: the PATCH itself is unconditional
because the REST API offers no conditional write for pull requests.

Parameters: `--pull-request`, `--title` (required), `--expected-title`,
`--dry-run`, `--owner`, `--repo`.

Exit 0 updated or no-op; 1 stale write; 2 blank title; 3 PR not found
(`Error.Type` `NotFound`) or API failure; 4 auth.

## get_branch_protection.py

Read-only. Combines classic branch protection
(`branches/{branch}/protection`) with ruleset-derived rules
(`rules/branches/{branch}`), because required status checks can live in
either. Reports required check contexts split by source, required approving
review count, stale-review dismissal, code-owner requirement, signatures,
admin enforcement, force-push and deletion permission. When the ruleset read
is refused (403), output carries `ruleset_rules_read: false` and a coverage
warning instead of a false clean bill.

Parameters: `--branch` (default main), `--owner`, `--repo`.

Exit 0 success; 2 usage error (blank `--branch`); 3 API failure, or the branch does not exist (`Error.Type` `NotFound`); 4 auth.

## get_workflow_runs.py (actions/)

Read-only. List workflow runs with filters. Covers run-level investigation
that `get_pr_checks.py` cannot: runs not tied to a PR (push, schedule,
workflow_dispatch), approval-waiting runs, failure archaeology.

Parameters: `--workflow` (ID or filename), `--branch`, `--event`, `--status`,
`--pull-request` (client-side filter), `--limit` (cap 100), `--page` (1-based,
newest runs first), `--owner`, `--repo`.

Exit 0 success; 2 invalid status, limit, or page; 3 API failure; 4 auth.

## get_workflow_run.py (actions/)

Read-only. One run in detail: status, jobs with conclusions and failed steps,
and pending environment deployments (`pending_deployments` endpoint), which
surfaces the environment-approval wait that otherwise only the Actions UI
shows. `waiting_on_environment_approval` is the boolean agents branch on.
Approving stays a human action in the GitHub UI.

It returns no log text. For the failed log of a run, use
`get_pr_check_logs.py --run-id <id>`. `get_workflow_run.py` reads the latest
attempt only.

Parameters: `--run-id` (required), `--owner`, `--repo`.

Exit 0 success; 2 usage error; 3 run not found (`Error.Type` `NotFound`) or API
failure; 4 auth.

## Gate-dispatched script usage

Fourteen scripts in the github skill's `pr` and `utils` script folders have no
examples or exit codes in their `--help`. The completion gate dispatches them, and the
`Verify dispatch closure against base` check compares each one byte for byte
with the base ref. Any edit to their source, including a help epilog, fails
that check. Their usage lives here instead.

Run each with `python3`, the way `SKILL.md` shows, using the path in the first column.
Exit codes follow ADR-035 unless a row says otherwise. They come from each
script's header docstring and its exit statements.

| Script | Examples (arguments) | Exit codes |
|---|---|---|
| `utils/check_github_transport.py` | `--output-format json` | 0 check completed, read `transport` for the verdict; 2 plugin lib missing; 3 quota refusal, transport wobble, or unexplained probe timeout; 4 credential fault or local credential hang |
| `pr/get_pr_context.py` | `--pull-request 123`; `--pull-request 123 --include-diff --include-changed-files`; `--pull-request 123 --field author_is_bot` | 0 ok; 1 invalid parameters; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`) or API failure; 4 auth |
| `pr/get_pr_checks.py` | `--pull-request 123`; `--pull-request 123 --wait --required-only --timeout-seconds 540`; `--pull-request 123 --required-only` | 0 all passing, skipped, or pending (read `RequiredState`, not the code alone); 1 a check failed; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`) or API error; 4 auth; 7 timeout with `--wait` |
| `pr/get_pr_review_threads.py` | `--pull-request 123`; `--pull-request 123 --unresolved-only --include-comments` | 0 ok; 1 invalid parameters; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`) or API failure; 4 auth |
| `pr/get_unresolved_review_threads.py` | `--pull-request 123`; `--pull-request 123 --include-comments --output-format json` | 0 snapshot returned, possibly incomplete (check `fetched_pages_complete`); 2 usage; 4 auth. API and pagination failures return 0 with `success: false`, not 3 |
| `pr/get_unaddressed_comments.py` | `--pull-request 123`; `--pull-request 123 --bot-only --only-unaddressed` | 0 ok; 3 API failure; 4 auth |
| `pr/add_pr_review_thread_reply.py` | `--thread-id PRRT_kwDOExample --body "Fixed in abc1234"`; `--thread-id PRRT_kwDOExample --body-file reply.md --resolve --pull-request 123 --expected-head-sha abc1234` | 0 ok; 2 usage or file not found; 3 API failure; 4 auth. `--resolve` needs an `--expected-*` flag |
| `pr/resolve_pr_review_thread.py` | `--thread-id PRRT_kwDOExample`; `--thread-id PRRT_kwDOExample --expected-pull-request 123`; `--pull-request 123 --all` | 0 ok; 1 a thread failed to resolve; 2 invalid parameters or plugin lib missing; 3 API failure; 4 auth |
| `pr/test_pr_merged.py` | `--pull-request 123`; `--pull-request 123 --exit-100-on-merged` | 0 query succeeded, read `merged`; 2 config error; 3 no such PR (`Error.Type` `NotFound`) or API failure; 4 auth; 100 merged, only with `--exit-100-on-merged` |
| `pr/test_pr_merge_ready.py` | `--pull-request 123`; `--pull-request 123 --expected-head-sha abc1234` | 0 ready to merge; 1 not ready; 2 usage or config error; 3 PR not found (`Error.Type` `NotFound`, do not retry) or API error; 4 auth |
| `pr/wait_for_unresolved_zero.py` | `--pull-request 123`; `--pull-request 123 --interval-seconds 180 --max-wait-seconds 900` | 0 three consecutive zero readings; 1 max wait elapsed; 2 invalid argument; 4 auth |
| `pr/check_suppressed_review_findings.py` | `--pull-request 123`; `--pull-request 123 --dispositions-file dispositions.json` | 0 report printed; 2 pull request number not positive, bad owner or repo, or plugin lib missing; 3 review fetch failed; 4 auth |
| `pr/check_review_thread_resolution_shas.py` | `--pull-request 123`; `--pull-request 123 --repo-path .` | 0 ok; 2 pull request number not positive, bad owner or repo, or plugin lib missing; 3 markdown parser missing or thread fetch failed; 4 auth |
| `pr/run_completion_gate.py` | `--pull-request 123`; `--pull-request 123 --json`; `--pull-request 123 --verify-config-only` | 0 all criteria passed; 1 a criterion failed or errored; 2 config or usage error, including an untrusted config; 3 external error or `verdict: unknown` |

### Resolved threads whose fix is gone

A resolved thread can cite a commit whose change a later commit reverted. Both
`check_review_thread_resolution_shas.py` and `test_pr_merge_ready.py` compare the
cited commit's change to the thread's file with the head. They read SHAs only from the
newest comment of a thread, so a commit cited before a later reply is not checked or
counted. They are advisory: the result changes no exit code and no gate, and a passing
completion gate does not show it.

- The checker gives such a reference the status `change-absent` and counts it in
  `change_absent_count`. `fix_evidence` is `present`, `absent`, `unknown`, or
  `not-checked`. `fix_detail` says why, except for `not-checked`: read `status`
  and `detail` there.
- `test_pr_merge_ready.py` lists it under `ResolvedThreadFixes.References`. `Checked`
  is false when the threads were skipped or not all read.
- `Unknown` and `fix_unknown_count` count references that could not be compared.
  `UnknownReasons` in `test_pr_merge_ready.py` counts them by reason, and the checker
  gives the reason in `fix_detail`. Reasons include a merge commit, a commit that
  did not change the thread's file, a binary file or one over 1 MiB, a fix that only
  moved, repeated, or indented text already in the file (unless the file was deleted,
  emptied, or is back to its text from before the fix), a file missing from a partial
  clone (git 2.45 or later fetches nothing), a git error or more than 32 MiB of git
  output, and the 30-second budget. `test_pr_merge_ready.py` also counts a commit that
  is missing from the clone or not an ancestor of the head. The checker gives those two
  the status `invalid` or `unreachable`.
- Read the thread again before you act on `change-absent`. A fix that was reworded
  from the first word to the last looks the same as a revert. So does a fix that moved
  into a file over 1 MiB, and a fix of a few words that moved to another file while
  its old file still has text. If the old file is gone or empty and the lines did not
  change, the fix is found.
- An empty list does not prove that every fix stands. Other new text can match a
  reverted fix by chance. For a match in another file, the checker's `fix_detail` shows
  `moved-to-another-file`. A match in the thread's own file shows nothing, and
  `test_pr_merge_ready.py` counts both in `Present` only. If the fix commit also created
  or renamed the file, all text in the file counts as the fix, so a revert of a small
  part reads as present.
