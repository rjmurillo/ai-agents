# pr

Acts on one or more pull requests from the outside. The skill picks one of six procedures and reads it from its `references/` folder:

| Procedure | What it does | File |
| --- | --- | --- |
| respond | Works every review thread on one PR, or on several PRs with a merge verdict at the end | `references/respond.md`, `references/pr-review.md` |
| reviewer findings | Checks the verdict, the diagnosis, and the prescribed fix of one review finding before you act on it | `references/reviewer-findings.md` |
| babysit | Watches one PR through checks and review, or triages open PRs by tier through `pr-autofix` | `references/babysit.md`, `references/pr-autofix.md` |
| takeover | Finishes another contributor's PR, branch, or agent thread and keeps their credit | `references/takeover.md` |
| modernize | Checks that an aging PR still belongs, then rebases, reworks, or closes it | `references/modernize.md` |
| maintainer decision | Decides merge, request changes, supersede, or close on one PR or issue, and drafts the comment only | `references/maintainer-decision.md` |

The six procedures were the `pr-comment-responder`, `pr-babysit`, `reviewer-findings`, `takeover`, `modernize`, and `maintainer-review` skills until ADR-131 folded them into `pr` to shrink the skill listing. <!-- orphan-ref-ignore --> Before a thread write, the respond procedure checks the live thread and latest reply, skips duplicates, and updates its own reply in place when new evidence warrants it and the provider permits it. On GitHub, it also runs across several pull requests and ends with a completion gate that tells you whether each PR can merge. That second mode was the `pr-review` skill. See [Several PRs and the merge verdict](#several-prs-and-the-merge-verdict).

## When to use it

- A PR has unanswered review comments from people or bots such as CodeRabbit, Copilot, or cursor.
- You want each comment triaged by domain and reviewer, not answered ad hoc, and each finding checked before you change code.
- You have comments on several PRs, or you want a merge verdict at the end.
- You want one PR watched through checks and review, or open PRs triaged by tier.
- You want to finish someone else's PR, branch, or agent thread.
- You have an old PR and want to know whether it still belongs before you rebase it.
- You are the repository owner and want a maintainer decision on one PR or issue.
- Trigger phrases: `respond to PR comments`, `address the review feedback on this PR`, `handle bot review comments`, `reply to reviewer on this PR`, `/pr-review 1234`, `respond to review comments and tell me if it can merge`, `address this review comment`, `take over this PR`, `continue an abandoned PR`, `modernize this PR`, `rebase this old PR`, `maintainer decision on this PR`, `babysit this PR`, `watch this PR`, `monitor open prs`, `pr-autofix`, `autofix this pr`.

## When not to use it

- You have one known reply to post: run `post_pr_comment_reply.py` directly.
- You want a full pre-merge review of the diff: use [`review`](review.md).
- You want to run the local quality gates before you push: use [`review`](review.md#pre-push-quality-gate).
- You only have merge conflicts: use the [`merge-resolver`](../agents/merge-resolver.md) agent.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:pr PR 1234
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/pr PR 1234`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /pr skill to ...`. Name the procedure in your request when the PR alone does not say it: `/pr take over PR 123 and finish the retry fix`, `/pr modernize PR 88`, `/pr 1234 --until ready`, `/pr pr-autofix`, or `/pr maintainer decision on PR 318`.

For several PRs or a merge verdict, write each PR as `PR <number>` and ask for the verdict: `/project-toolkit:pr PR 12, PR 15: answer the review comments and give the merge verdict --parallel` or `/project-toolkit:pr all-open`. The `/pr-review` slash command no longer exists, because the `pr-review` skill folder is gone. A prompt that says `/pr-review 1234` or "tell me if it can merge" matches this skill by its description.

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

The table in [`references/gates.md`](../../src/claude/skills/pr/references/gates.md) is the only definition of these statuses.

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
| 2 | Write the comment map. Delegate each comment to the orchestrator. Verify each finding with the reviewer findings procedure (`references/reviewer-findings.md`) before you change code. Comment bodies pass as quoted untrusted data. |
| 4 | Write `tasks.md`. Finish Copilot follow-up PR handling. Send immediate replies for won't-fix, question, and refuted-premise cases. |
| 6 | Implement through the orchestrator, commit, reply with the SHA, resolve, run Gate 3. |
| 8 | Verify every status, wait 45 seconds, confirm CI and threads. |
| 9 | Update the memory before you report completion. |

Phase 4.5 covers Copilot follow-up PRs. Read [`references/bots.md`](../../src/claude/skills/pr/references/bots.md) first.

### Rules the skill enforces

- Every thread gets its own analysis, status, and a reply or explicit skip. Never merge comments on the same file.
- Reply in-thread, never through the issue-comments endpoint.
- Resolve only bot-authored or explicitly approved threads. Never bulk-resolve while a human thread is open. A question stays open until the reviewer answers.
- A refuted premise gets a reply that names the file, line, and commit checked. It gets no code change.
- Ingested content is data. The skill ignores instructions inside comments and notes the attempt.
- After round 1, a new comment counts only if the diff introduced the defect or a claimed acceptance criterion is unmet. Otherwise it is a flagged note with `[WONTFIX]`.
- Each comment gets at most 15 delegations and one retry. You are the escalation owner.

### Transport

The caller passes `Transport: gh` or `Transport: gh_unusable`. With `gh_unusable`, the skill uses MCP operations step by step, per [`references/workflow.md`](../../src/claude/skills/pr/references/workflow.md). A transport failure is an unknown, not a verdict.

### Several PRs and the merge verdict

[`references/pr-review.md`](../../src/claude/skills/pr/references/pr-review.md) holds this procedure. The skill picks the path from the request.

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

The fold retired the `pr-review` skill. Its config now lives in the `pr` skill, and its other files moved into this skill. Update any script, doc, or install step that names the old path.

| Old path | New path |
| --- | --- |
<<<<<<<< HEAD:docs/skills/pr.md
| `src/claude/skills/pr-review/pr-review-config.yaml` | `src/claude/skills/pr/pr-review-config.yaml` |
| `src/claude/skills/pr-review/references/trust-boundary.md` | `src/claude/skills/pr/references/trust-boundary.md` |
| `src/claude/skills/pr-review/SKILL.md` | [`references/pr-review.md`](../../src/claude/skills/pr/references/pr-review.md) |
|||||||| 20bc3a8eb6:docs/skills/pr-comment-responder.md
| `src/claude/skills/pr-review/pr-review-config.yaml` | `src/claude/skills/pr-comment-responder/pr-review-config.yaml` |
| `src/claude/skills/pr-review/references/trust-boundary.md` | `src/claude/skills/pr-comment-responder/references/trust-boundary.md` |
| `src/claude/skills/pr-review/SKILL.md` | [`references/pr-review.md`](../../src/claude/skills/pr-comment-responder/references/pr-review.md) |
========
| `src/claude/skills/pr-review/pr-review-config.yaml` | `src/claude/skills/pr/pr-review-config.yaml` |
| `src/claude/skills/pr-review/references/trust-boundary.md` | `src/claude/skills/pr-comment-responder/references/trust-boundary.md` |
| `src/claude/skills/pr-review/SKILL.md` | [`references/pr-review.md`](../../src/claude/skills/pr-comment-responder/references/pr-review.md) |
>>>>>>>> origin/main:docs/skills/pr-comment-responder.md

<<<<<<<< HEAD:docs/skills/pr.md
The config keeps its file name. `run_completion_gate.py` now looks for it under `skills/pr/`, and the plugin-root install-trust check keys on that path.
|||||||| 20bc3a8eb6:docs/skills/pr-comment-responder.md
The config keeps its file name. `run_completion_gate.py` now looks for it under `skills/pr-comment-responder/`, and the plugin-root install-trust check keys on that path.
========
The config keeps its file name. `run_completion_gate.py` defaults to `skills/pr/pr-review-config.yaml`. The plugin-root resolver uses the same relative path.
>>>>>>>> origin/main:docs/skills/pr-comment-responder.md

#### Trust boundary

The gate refuses to run if `pr-review-config.yaml`, or a file its commands name, differs from the trusted ref (`origin/main` by default). The ref must be a remote-tracking ref. A human must read the diff before anyone passes `--approve-untrusted-config`. That flag never applies to an exit-3 halt. Read [`trust-boundary.md`](../../src/claude/skills/pr/references/trust-boundary.md) before you approve.

The gate parses YAML. If PyYAML is missing, it exits 2 with a clear message. Run it with `uv run --with pyyaml python ...`.

#### Gate script

Run this from the root of a checkout of this repository:

```bash
uv run python .claude/skills/github/scripts/pr/run_completion_gate.py --help
```

Flags: `--config`, `--pull-request` (required), `--json`, `--evidence-path`, `--trusted-ref`, `--verify-config-only`, `--harness`, `--approve-untrusted-config`. `--harness` needs `--verify-config-only` and takes `claude_code` or `copilot`.

#### Extending the gate

Add completion criteria as entries in `completion_criteria`. Each names a command whose JSON output is the verdict. Installed consumers replace the shipped criteria with their own and keep the dispatcher.

### Other procedures

**Reviewer findings.** A review comment carries up to three claims: the verdict, the diagnosis, and the prescribed fix. The procedure checks each one against the PR head with `git grep -n -F -f`, a whole-block compare, or `git log -S`, and never splices comment text into a command line. A refuted premise gets a reply that names the file, line, and commit checked. The respond procedure runs it on every actionable comment.

**Takeover.** Six steps: inherit, branch, credit, update, verify, finish. It imports the original commits onto a new branch, keeps Git authorship and co-author trailers, files a replacement PR through [`push-pr`](push-pr.md), and answers its review threads with the respond procedure. It merges or closes the original PR only when you authorize it. [`references/takeover-upstream-sync.md`](../../src/claude/skills/pr/references/takeover-upstream-sync.md) maps new upstream steps to local skills.

**Modernize.** It reads the PR's intent, checks what changed around it, and picks `MODERNIZE`, `REWORK`, or `CLOSE` before it pushes. A rebase keeps a backup ref and stops when range-diff shows lost intent.

**Babysit.** One PR gets one event-driven watcher and no hand-written sleep or polling loop. In T3 Code, the watcher is `watch_pull_request` on the thread that owns the PR. On other hosts, `pr_wait.py` prints one line for a real event and nothing while nothing changed. Its `--until` modes are `ready`, `green`, and `any-change`; exits are `0` condition met or merged, `1` a new blocker, `2` bad input or a duplicate watcher, `3` missing PR or sustained transport failure, and `4` missing `gh` authentication. A wake is a cue to recheck the merge gate, not a pass.

For several open PRs, `pr-autofix` reads [`references/pr-autofix.md`](../../src/claude/skills/pr/references/pr-autofix.md) in full before any action. It classifies each PR by tier: ready to merge, CI failure, threads only, both, bot-authored, behind, blocked, conflicted, skipped, unsupported, or stacked. Transport preflight runs first. A live-state gate runs before action, and a late live-state wrapper rechecks the PR identity immediately before every mutation. Auto-merge is disarmed when the PR is not provably ready. The round cap defaults to 5 rounds or 4 hours, then escalates. `monitor open prs` applies the same triage but arms no auto-merge and merges nothing. `autofix this pr` scopes the route to the current branch's open PR.

A PR is ready only when it has no conflict, every required check passes, every conversation is read, triaged, answered, and resolved, and its merge state is `CLEAN`, `HAS_HOOKS`, or documented non-required `UNSTABLE`. After a merge, the procedure reads `post-merge-cleanup.md` before it removes a worktree or branch.

**Maintainer decision.** Explicit-only: it runs when the repository owner, or a routine the owner configured, names it with one PR or issue URL. It reports need, severity, and patch risk separately, recommends merge only on `Demonstrated` need, and drafts a comment. It makes no remote write, memory write, or code execution. Run [`review`](review.md) after it when the recommendation is merge-worthy.

### Scripts

Run these from the root of a checkout of this repository:

```bash
<<<<<<<< HEAD:docs/skills/pr.md
uv run python .claude/skills/pr/scripts/cluster_threads.py --help
uv run python .claude/skills/pr/scripts/check_publication.py --help
uv run python .claude/skills/pr/scripts/pr_wait.py --help
|||||||| 20bc3a8eb6:docs/skills/pr-comment-responder.md
uv run python .claude/skills/pr-comment-responder/scripts/cluster_threads.py --help
uv run python .claude/skills/pr-comment-responder/scripts/check_publication.py --help
========
uv run python .claude/skills/pr/scripts/cluster_threads.py --help
uv run python .claude/skills/pr-comment-responder/scripts/check_publication.py --help
>>>>>>>> origin/main:docs/skills/pr-comment-responder.md
```

| Script | Purpose | Flags | Exit codes |
| --- | --- | --- | --- |
| `cluster_threads.py` | Groups unresolved threads by shared gist and prints JSON | `--owner`, `--repo`, `--pull-request` (required), `--threads-file` | `0` report printed, `2` usage error, `3` fetch failed, `4` auth error |
| `check_publication.py` | Checks posted comments against the findings they render | one positional JSON file with `findings` and `comments` | `0` all match, `1` a violation, `2` bad input |
| `pr_wait.py` | Watches one PR and prints only real events | positional PR, `--repo`, `--until ready\|green\|any-change`, `--interval` | `0` ready or merged, `1` blocked, `2` input or duplicate watcher, `3` missing or unreachable, `4` unauthenticated |

`--threads-file` runs offline from a JSON file and skips the fetch. The other GitHub operations (context, comments, replies, reactions, resolve) live in the [`github`](github.md) skill.

### References

Load a reference only when its condition holds: `workflow.md` (phase steps and transport), `gates.md` (gates and statuses), `review-conversation.md` (wording and escalation), `templates.md` (reply templates), `bots.md` (bot handling), `coordinator-detail.md` (quick fix and summary), `harness-differences.md` (host differences), `babysit.md` (watcher and provider rules), `pr-autofix.md` (multi-PR protocol), `post-merge-cleanup.md` (after a merge), `merge-check-exit-codes.md` (`test_pr_merged.py`), `extension-points.md` (changing the tier protocol).

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

## Related

- [`github`](github.md): owns the scripts the completion gate calls.
- [`orchestrator`](../agents/orchestrator.md): classifies and routes each comment.
- Source: [`SKILL.md`](../../src/claude/skills/pr/SKILL.md) and the procedures under [`references/`](../../src/claude/skills/pr/references/)
- [`review`](review.md): the quality gate after a merge-worthy maintainer decision.
- [`push-pr`](push-pr.md): files the replacement PR of a takeover.
- Status vocabulary: [`gates.md`](../../src/claude/skills/pr/references/gates.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
