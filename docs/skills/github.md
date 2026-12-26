# github

Runs GitHub operations through Python scripts instead of raw `gh`. You get pull requests, issues, review threads, CI checks, labels, milestones, and merges, each with a JSON result and a stable exit code.

## When to use it

- You work with pull requests, issues, review comments, CI checks, or milestones.
- You say `add label to issue`, `check CI status`, `respond to review comments`, or `close issue`.
- You paste a `github.com` or gist URL, or say `analyze this PR`. The skill reads the link through the API, never as a web page. The procedure is in `references/url-intercept.md`.

## When not to use it

- You want a code-quality verdict on a PR before merge: use [`review`](review.md).
- You want to answer every review thread on a PR: use [pr](pr.md).

## Quick start

This skill has no short slash command, so the agent usually loads it for you. In Claude Code you can still type `/project-toolkit:github`. The agent loads it when your request matches. To ask for it by name, say:

```text
Use the github skill to check CI status on PR 123.
```

The agent checks which transport works, picks the script that fits, runs it, and reads the JSON. You see the check results, or the error and its cause.

## What you get

Most scripts print one JSON envelope (ADR-103):

```json
{
  "Success": true,
  "Data": { "Number": 42, "Title": "..." },
  "Error": null,
  "Metadata": { "Script": "get_pr_checks.py", "Version": "1.0.0", "Timestamp": "..." }
}
```

When the envelope reports an error, `Success` is `false` and `Error` carries `Message`, `Code`, and `Type`.

Many `pr/` scripts print a flat object instead, and the key case differs from script to script. The skill's `references/output-shapes.md` lists where the payload sits and which keys it has for each `pr/` script. An authentication failure prints a message on stderr and no JSON.

Exit codes follow ADR-035:

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Logic error |
| 2 | Config or usage error |
| 3 | External failure, including a missing PR, issue, or milestone. `Error.Type` is `NotFound` for a missing object |
| 4 | Auth error |

Some scripts add their own meaning to a code. For example, `triage_red_check.py` exits `0` when the check is green on main, `1` when it is red on main, and `3` when it cannot tell.

## Advanced use

**Edit a PR body.** Run `edit_pr_body.py` from a checkout of the PR repository with the PR base branch fetched. Before it writes, the editor runs the base branch's copy of `scripts/validation/pr_description.py`, the validator CI runs, against GitHub's PR file list. It exits `1` with the findings when the body claims files outside the PR diff, `1` when the PR base, head, or body changed during the check, `2` when the check cannot run, or `3` when GitHub cannot be read. The current body stays in place in each case. A base branch without that validator skips the check and reports a warning. The editor does not honor the `description-validation-bypass` label.

**Pick a transport first.** `gh` can be installed and hold a token, yet be refused for a whole session (agent sandboxes that proxy egress do this). Run the preflight once, before the first GitHub call. From the root of a checkout of this repository:

```bash
uv run python .claude/skills/github/scripts/utils/check_github_transport.py
```

| Result | Do this |
| --- | --- |
| `Transport: gh` (exit 0) | Use the scripts. |
| `Transport: gh_unusable` (exit 0) | Route the work through the GitHub MCP operations. Do not retry the scripts. Confirm the operations you need are exposed first. |
| Exit 3 or 4 | Not a transport problem. It is a quota window or a fixable token. |

A transport failure is an unknown, never a verdict. Do not report a PR as blocked or red because the API was unreachable. The script-to-tool map is in [`transport-routing.md`](../../src/claude/skills/github/references/transport-routing.md).

Scripts share library discovery through the internal `skill_bootstrap.py` helper.
It checks plugin-root environment variables before using the caller's fallback.
It exits `2` when the selected library directory does not exist.

**Script groups.** Each group lives under `scripts/` in the skill:

| Group | Examples |
| --- | --- |
| `pr/` read | `get_pull_requests.py`, `pr_evidence_rules.py`, `get_pr_context.py`, `get_pr_checks.py`, `get_pr_check_logs.py`, `triage_red_check.py`, `get_pr_review_comments.py`, `get_pr_review_threads.py`, `get_pr_reviews.py`, `test_pr_merge_ready.py`, `why_pr_blocked.py`, `detect_stale_bot_review.py` |
| `pr/` write | `new_pr.py`, `post_pr_comment_reply.py`, `add_pr_review_thread_reply.py`, `resolve_pr_review_thread.py`, `set_pr_auto_merge.py`, `update_pr_branch.py`, `rerun_failed_jobs.py`, `set_pr_ready.py`, `close_pr.py`, `merge_pr.py`, `edit_pr_title.py`, `dismiss_pr_review.py`, `dismiss_code_scanning_alert.py` |
| `issue/` | `get_issue_context.py`, `new_issue.py`, `close_issue.py`, `set_issue_labels.py`, `set_issue_milestone.py`, `post_issue_comment.py`, `edit_issue_comment.py`, `minimize_issue_comment.py`, `set_issue_relationship.py`, `get_issue_relationships.py` |
| `milestone/` | `get_latest_semantic_milestone.py`, `set_item_milestone.py` |
| `reactions/` | `add_comment_reaction.py` (batch mode) |
| `notifications/` | `get_actionable_items.py` |
| `repo/` | `get_branch_protection.py` |
| `actions/` | `get_workflow_runs.py`, `get_workflow_run.py` |
| `utils/` | `check_github_transport.py`, `extract_github_context.py` |

The full parameter list is in [`script-catalog.md`](../../src/claude/skills/github/references/script-catalog.md). Its last section lists the gate scripts and their exit codes. Run any script with `--help` first:

```bash
uv run python .claude/skills/github/scripts/pr/get_pr_checks.py --help
uv run python .claude/skills/github/scripts/pr/new_pr.py --help
```

A read-only example, from a checkout:

```bash
uv run python .claude/skills/github/scripts/pr/get_pr_context.py --pull-request 123 --include-changed-files
```

**Output format.** Every command under `scripts/pr/` accepts `--output-format {json,human,auto}`. `json` prints only JSON on stdout. `human` prints readable text; `wait_for_unresolved_zero.py` still prints JSON when it cannot parse its arguments. `auto`, the default, prints JSON when stdout is redirected, except in the commands whose `--help` says it keeps text, such as `new_pr.py` and `run_completion_gate.py`.

`get_pr_checks.py` takes `--wait`, `--timeout-seconds`, `--required-only`, and `--output-format {json,human,auto}`. Keep `--wait` at or below 570 seconds, because the agent tool call is killed at 600 seconds. Under `--wait` it wakes early on a finished check suite or a push when `gh event listen` works (gh 2.105.0 or later, GitHub Event Streams access), and otherwise re-reads every 10 seconds; exit codes are the same either way.

**Required versus optional checks.** Only checks the base-branch ruleset requires block a merge. Pass `--required-only` and read `Data.RequiredState` to wait on those alone. An optional check, a job waiting on an environment approval, or a review bot that has not posted never holds a merge. See [`required-vs-optional-checks.md`](../../src/claude/skills/github/references/required-vs-optional-checks.md).

**Failed logs without a PR.** `get_pr_check_logs.py --run-id <id>` returns the failed job logs of any workflow run, such as a red push run on `main`. Add `--job-id` or `--check-name` for one job. After a rerun, add `--attempt <n>` to read an earlier attempt (1 is the original run). Without it the script reads the attempt of `--job-id`, or else the latest. Add `--tail-lines <n>` for the last lines of each log, in `Tail`. Each result has `LogScope`: `job` for that job's own text, `run` for the whole run. `LogScopeReason` says why a job's log could not be read, or that the run attempt is unknown and the text is from the latest attempt. `get_workflow_run.py` returns job and step names only. A snippet of a `gh run view` log names its `Job` and `Step` once. The variables of a step's `env:` block are left out, and their count is shown.

In a network-restricted sandbox, the read-only scripts under `scripts/pr/` run with a bare Python interpreter, not `uv run`. `uv run` resolves the whole project environment and times out with no network.

**The PR of your branch.** `get_pull_requests.py --current-branch` returns the PR of the checked-out branch, in any state, or an empty list. It also finds a PR whose head is a fork. `--head <branch>` matches the name alone, so a fork that reuses the name matches too.

**Bot reviews that block a merge.** `detect_stale_bot_review.py` classifies a bot `CHANGES_REQUESTED` review and never dismisses it. `DISMISSAL_HANDOFF` means the review is stale. `HUNK_ROUND_CAP` means the bot requested changes on the same hunk in 3 or more rounds, so the agent stops editing there. Both print the dismissal command for you to run.

**Duplicate issues.** `close_issue.py --issue <n> --duplicate-of <canonical>` closes an issue as a duplicate, and GitHub records which issue it duplicates. It takes `123`, `#123`, or `owner/repo#123`, and replaces `--reason`. On a closed issue it sets or changes the link. It exits `3` when GitHub does not record the link.

**Mutating scripts.** Most take `--dry-run`. `merge_pr.py` pins the merge to the reviewed head with `--expected-head-sha`, then reads back and audits the result. `update_pr_branch.py` and `set_pr_ready.py` return exit `1` with `head_moved` when the head differs from `--expected-head-sha`. `rerun_failed_jobs.py` returns exit `100` for `cannot_be_retried`. Never retry by pushing an empty commit.

**PRs that edit a baseline.** `merge_pr.py` returns exit `100` when the PR edits a violation baseline file (the last word of the name is `baseline`, with extension `.txt`, `.json`, `.yml`, or `.yaml`, or `budget`, with extension `.txt` or `.json`) and its head is behind the base: run `update_pr_branch.py`, wait for checks, then merge. For the same PR, `test_pr_merge_ready.py` reports `StaleBaseline`, and tier `BEHIND` unless the PR is a draft, `DIRTY`, `UNSUPPORTED`, or `BLOCKED` with no other work. In a stack, each PR must be fresh against its own base, and `merge_pr.py` alone also checks the stack as one tree: any landing PR can hold the edit, and the head must contain the base and every lower head. Update a stack from the bottom up. Baseline counts kept in code are not detected, and neither is auto-merge that was armed in the GitHub UI, or before a later push added the baseline edit. `set_pr_auto_merge.py --enable` and `merge_pr.py --auto` refuse every PR that edits a baseline (exit `3` and `100`), because the base can move after the PR is queued.

**Code-scanning dismissals.** The maintainer supplies `--owner`, `--repo`, `--alert-number`, `--reason`, and a nonblank `--comment` of up to 280 characters recording the evidence. The command targets `github.com`. Run `dismiss_code_scanning_alert.py` with `--dry-run` to check the alert, then omit that flag to save the dismissal. The `/review` reader only reports alerts.

**Issue provenance.** `new_issue.py` requires `--source`. Use `human` when an explicit human request selected the issue. Use `agent` for anything an agent chose, and add `--blocked-by` and `--signal` as Step 0 evidence. Blank answers or conflicting `source:*` labels exit `2` before any GitHub call, and one error names every problem found. Raw `gh issue create` and the MCP `issue_write` tool bypass this check.

**Issue links.** A `#<number>` in an issue body sets no parent, dependency, or relation. Use `set_issue_relationship.py` with `--relation` set to `parent`, `sub-issue`, `blocked-by`, `blocking`, or `relates-to`. Pull requests cannot be linked this way. Use a closing keyword (`Closes`, `Fixes`, or `Resolves`) in the PR description instead. See [`issue-relationships.md`](../../src/claude/skills/github/references/issue-relationships.md).

**Common traps.**

- A reply to a review thread does not resolve it. When the thread is yours to resolve (bot-authored, or explicitly approved), call `resolve_pr_review_thread.py` after the reply. See [pr](pr.md).
- Post several reactions with batch mode in `add_comment_reaction.py`, not one call each.
- Use `--marker` on `post_issue_comment.py` to avoid duplicate comments.
- For a pasted URL, `references/url-intercept.md` picks the route by URL type: a script for a PR or issue, `gh api` for the rest. Fragments such as `#discussion_r<id>` go to the single-comment endpoint. Gist URLs go to `gh api gists/<id>`, and a pinned revision stays pinned. After routing, `scripts/url/test_url_routing.py --url <url>` checks the route; it exits 1 for an invalid URL or a URL type it does not cover.
- A resolved thread does not prove that its fix still stands. `test_pr_merge_ready.py` lists each thread whose cited fix is not at the head under `ResolvedThreadFixes`, and `check_review_thread_resolution_shas.py` gives it the status `change-absent`. Both read SHAs only from the newest comment of a thread. Both are advisory and change no exit code, and a passing completion gate does not show them. Read the thread again before you merge. An empty list is not proof: `Unknown` counts the fixes that could not be compared, and `UnknownReasons` says why.
- `mergeStateStatus: blocked` is a cached field. Run `why_pr_blocked.py` first. It names failing or missing required checks, unresolved threads, merge conflicts, and a review requesting changes. It counts that review only when the base branch has a `pull_request` ruleset rule. It does not read classic branch protection or required approval counts.

To test a workflow locally with `act`, the skill bundles `test_workflow_locally.py`:

```bash
uv run python .claude/skills/github/scripts/test_workflow_locally.py --help
```

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [pr](pr.md): works review threads using these scripts.
- [`ship`](ship.md) checks the branch, pushes it and opens a PR.
- [`autoplan`](autoplan.md): routes PR, issue, label, and milestone requests here.
- Source: [`SKILL.md`](../../src/claude/skills/github/SKILL.md)
- Reference: [`api-reference.md`](../../src/claude/skills/github/references/api-reference.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
