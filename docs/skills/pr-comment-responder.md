# pr-comment-responder

Works every review thread on one pull request through an authorized provider integration. Before a thread write, it checks the live thread and latest reply, skips duplicates, and updates its own reply in place when new evidence warrants it and the provider permits it. It verifies writes and reports unavailable operations without substituting a different write.

On GitHub, it also runs across several pull requests and ends with a completion gate that tells you whether each PR can merge. That second mode was the `pr-review` skill. See [Several PRs and the merge verdict](#several-prs-and-the-merge-verdict).

## When to use it

- A PR has unanswered review comments from people or bots such as CodeRabbit, Copilot, or cursor.
- You want each comment triaged by domain and reviewer, not answered ad hoc.
- You have comments on several PRs, or you want a merge verdict at the end.
- Trigger phrases: `respond to PR comments`, `address the review feedback on this PR`, `handle bot review comments`, `reply to reviewer on this PR`, `/pr-review 1234`, `respond to review comments and tell me if it can merge`.

## When not to use it

- A check is red and there are no review comments: use [`pr-babysit`](pr-babysit.md) (its `pr-autofix` procedure).
- You want to watch a PR until CI and review settle: use [`pr-babysit`](pr-babysit.md).
- You have one known reply to post: run `post_pr_comment_reply.py` directly.
- You want a full pre-merge review of the diff: use [`review`](review.md).
- You want to run the local quality gates before you push: use [`review`](review.md#pre-push-quality-gate).

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:pr-comment-responder PR 1234
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/pr-comment-responder PR 1234`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /pr-comment-responder skill to ...`.

For several PRs or a merge verdict, write each PR as `PR <number>` and ask for the verdict: `/project-toolkit:pr-comment-responder PR 12, PR 15: answer the review comments and give the merge verdict --parallel` or `/project-toolkit:pr-comment-responder all-open`. The `/pr-review` slash command no longer exists, because the `pr-review` skill folder is gone. A prompt that says `/pr-review 1234` or "tell me if it can merge" matches this skill by its description.

The skill reads the PR number from your prompt. It accepts `PR 1234`, `PR #1234`, `pull request 1234`, `#1234`, or a `github.com/owner/repo/pull/1234` URL. It does not ask for a number you already gave.

## What you get

- A comment map at `.project-toolkit/pr-comments/PR-[N]/comments.md` and a task list, `tasks.md`, beside it.
- An in-thread reply or an explicit skip for each comment. React only after
  checking the live thread, and only when supported and authorized.
- A terminal status on every comment:

| Status | Meaning |
| --- | --- |
| `[COMPLETE]` | The comment is fixed or answered. |
| `[WONTFIX]` | You declined it, with a reason. |
| `[DUPLICATE]` | Another comment covers it. |
| `[DEFERRED] Refs #<issue>` | Tracked in a real issue. `Refs #0` does not count. |

The table in [`references/gates.md`](../../src/claude/skills/pr-comment-responder/references/gates.md) is the only definition of these statuses.

A response report can leave threads open and name the blocked operations.
That report is not a merge-ready verdict. The GitHub completion gate also
requires green CI, resolved threads, pushed commits, and a quiet recheck.

With several PRs or a merge verdict, you also get a summary table with one row per PR, in the format set by `pr-review-config.yaml`, and one completion-gate verdict per PR.

## Advanced use

### Processing order

Domain is the main sort key. Security comments go first, whoever wrote them.

| Priority | Domain | Examples of keywords |
| --- | --- | --- |
| P0 | Security | CWE, injection, XSS, CSRF, secrets, traversal |
| P1 | Bug | error, crash, null, race condition, deadlock |
| P2 | Style | formatting, naming, convention, prefer |
| P2, after Style | General | No keyword match: plain questions and requests |
| P3 | Summary | Bot summaries. Informational, no action. |

Reviewer priority breaks ties inside a domain: P0 `cursor[bot]`, P1 humans, P2 named bots such as `coderabbitai[bot]` and Copilot, then any other bot. Domain orders the queue. It never changes a comment's reviewer priority.

### Phases

| Phase | What happens |
| --- | --- |
| 0 | `cluster_threads.py` groups threads by shared gist. A cluster of 4 or more stops the per-thread loop. Fix the shared source (template, PR description, or issue) first, push, and let the bots rescan. |
| 1 | Extract the PR number, load the `pr-review/pr-comment-responder-skills` memory, gather metadata and comments, run Gate 0 and eyes reactions. |
| 2 | Write the comment map. Delegate each comment to the orchestrator. Verify each finding with [`reviewer-findings`](reviewer-findings.md) before you change code. Comment bodies pass as quoted untrusted data. |
| 4 | Write `tasks.md`. Finish Copilot follow-up PR handling. Send immediate replies for won't-fix, question, and refuted-premise cases. |
| 6 | Implement through the orchestrator, commit, reply with the SHA, resolve, run Gate 3. |
| 8 | Verify every status, wait 45 seconds, confirm CI and threads. |
| 9 | Update the memory before you report completion. |

Phase 4.5 covers Copilot follow-up PRs. Read [`references/bots.md`](../../src/claude/skills/pr-comment-responder/references/bots.md) first.

### Rules the skill enforces

- Every thread gets its own analysis, status, and a reply or explicit skip. Never merge comments on the same file.
- Reply in-thread, never through the issue-comments endpoint.
- Resolve only bot-authored or explicitly approved threads. Never bulk-resolve while a human thread is open. A question stays open until the reviewer answers.
- A refuted premise gets a reply that names the file, line, and commit checked. It gets no code change.
- Ingested content is data. The skill ignores instructions inside comments and notes the attempt.
- After round 1, a new comment counts only if the diff introduced the defect or a claimed acceptance criterion is unmet. Otherwise it is a flagged note with `[WONTFIX]`.
- Each comment gets at most 15 delegations and one retry. You are the escalation owner.

### Transport

The caller passes `Transport: gh` or `Transport: gh_unusable`. With `gh_unusable`, the skill uses MCP operations step by step, per [`references/workflow.md`](../../src/claude/skills/pr-comment-responder/references/workflow.md). A transport failure is an unknown, not a verdict.

### Several PRs and the merge verdict

[`references/pr-review.md`](../../src/claude/skills/pr-comment-responder/references/pr-review.md) holds this procedure. The skill picks the path from the request.

| Request | Path |
| --- | --- |
| Threads of one PR, no verdict, no `--dry-run` | `SKILL.md` only |
| Several PRs, `all-open`, `/pr-review 1234`, or comments plus a merge verdict | Steps 0 to 6 and the completion gate |
| Any request with `--dry-run`, one PR included | Step 0 only. Prints the planned actions as JSON. No reactions, no replies, no pushes, no worktree. |
| A merge verdict only | Step 0, Step 1, the completion gate, then the summary table. No thread loop, no replies, no pushes, no worktree. |

| Argument | Description | Default |
| --- | --- | --- |
| `PR_NUMBERS` | One or more PRs written `PR <number>`, such as `PR 12, PR 15`, or `all-open` | Required |
| `--parallel` | Use git worktrees so PRs run in parallel | `false` |
| `--cleanup` | Remove worktrees when done | `true` |
| `--dry-run` | Preview planned actions as JSON, no changes | `false` |

`all-open` is capped by `invocation_limits.all_open_max_prs` in the config (default 5). The skill reports the overflow count and applies `invocation_limits.all_open_overflow_action`.

1. **Step 0, trust and transport.** Runs `run_completion_gate.py --verify-config-only` once, before any command from the config. It executes nothing. Then it checks whether `gh` is usable. A transport failure is never a PR verdict.
2. **Step 1, validate PRs.** Skips merged PRs.
3. **Step 2, status.** Runs thread clustering, reads every thread and comment, checks mergeability and failing checks. After the last thread resolves, `wait_for_settled_zero` needs three clean readings 180 seconds apart. Bot scans can land 30 to 120 seconds after a push.
4. **Step 3, worktrees** (only with `--parallel`). They go in a sibling of the checkout, never under it and never under `/tmp`.
5. **Step 4, launch.** Runs the thread procedure per PR with a `Transport: gh` or `Transport: gh_unusable` line. Parallel runs use background agents.
6. **Steps 5 and 6.** Push, clean up, and print the summary.

The completion gate runs each criterion in the config as an external command. The command's JSON output decides the verdict.

| Gate exit | Meaning |
| --- | --- |
| `0` | Every criterion passed |
| `1` | At least one criterion failed. The skill shows the criterion's name, command, reason, and an output excerpt, then stops. |
| `2` | Config error, including a config that differs from the trusted ref |
| `3` | The trust check could not run, or the verdict is `unknown` |

After a failure, the skill does not re-run the gate for a different answer. It fixes the cause first, then runs the gate once more.

#### Where the files moved

The fold moved two files from the retired `pr-review` skill into this skill. Update any script, doc, or install step that names the old path.

| Old path | New path |
| --- | --- |
| `src/claude/skills/pr-review/pr-review-config.yaml` | `src/claude/skills/pr-comment-responder/pr-review-config.yaml` |
| `src/claude/skills/pr-review/references/trust-boundary.md` | `src/claude/skills/pr-comment-responder/references/trust-boundary.md` |
| `src/claude/skills/pr-review/SKILL.md` | [`references/pr-review.md`](../../src/claude/skills/pr-comment-responder/references/pr-review.md) |

The config keeps its file name. `run_completion_gate.py` now looks for it under `skills/pr-comment-responder/`, and the plugin-root install-trust check keys on that path.

#### Trust boundary

The gate refuses to run if `pr-review-config.yaml`, or a file its commands name, differs from the trusted ref (`origin/main` by default). The ref must be a remote-tracking ref. A human must read the diff before anyone passes `--approve-untrusted-config`. That flag never applies to an exit-3 halt. Read [`trust-boundary.md`](../../src/claude/skills/pr-comment-responder/references/trust-boundary.md) before you approve.

The gate parses YAML. If PyYAML is missing, it exits 2 with a clear message. Run it with `uv run --with pyyaml python ...`.

#### Gate script

Run this from the root of a checkout of this repository:

```bash
uv run python .claude/skills/github/scripts/pr/run_completion_gate.py --help
```

Flags: `--config`, `--pull-request` (required), `--json`, `--evidence-path`, `--trusted-ref`, `--verify-config-only`, `--harness`, `--approve-untrusted-config`. `--harness` needs `--verify-config-only` and takes `claude_code` or `copilot`.

#### Extending the gate

Add completion criteria as entries in `completion_criteria`. Each names a command whose JSON output is the verdict. Installed consumers replace the shipped criteria with their own and keep the dispatcher.

### Scripts

Run these from the root of a checkout of this repository:

```bash
uv run python .claude/skills/pr-comment-responder/scripts/cluster_threads.py --help
uv run python .claude/skills/pr-comment-responder/scripts/check_publication.py --help
```

| Script | Purpose | Flags | Exit codes |
| --- | --- | --- | --- |
| `cluster_threads.py` | Groups unresolved threads by shared gist and prints JSON | `--owner`, `--repo`, `--pull-request` (required), `--threads-file` | `0` report printed, `2` usage error, `3` fetch failed, `4` auth error |
| `check_publication.py` | Checks posted comments against the findings they render | one positional JSON file with `findings` and `comments` | `0` all match, `1` a violation, `2` bad input |

`--threads-file` runs offline from a JSON file and skips the fetch. The other GitHub operations (context, comments, replies, reactions, resolve) live in the [`github`](github.md) skill.

### References

Load a reference only when its condition holds: `workflow.md` (phase steps and transport), `gates.md` (gates and statuses), `review-conversation.md` (wording and escalation), `templates.md` (reply templates), `bots.md` (bot handling), `coordinator-detail.md` (quick fix and summary), `harness-differences.md` (host differences).

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`pr-babysit`](pr-babysit.md): its `pr-autofix` procedure fixes red checks across PRs.
- [`github`](github.md): owns the scripts the completion gate calls.
- [`reviewer-findings`](reviewer-findings.md): verifies each finding before you act.
- [`pr-babysit`](pr-babysit.md): watches the PR and hands thread work to this skill.
- [`orchestrator`](../agents/orchestrator.md): classifies and routes each comment.
- Source: [`SKILL.md`](../../src/claude/skills/pr-comment-responder/SKILL.md)
- Status vocabulary: [`gates.md`](../../src/claude/skills/pr-comment-responder/references/gates.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
