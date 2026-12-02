# pr-babysit

Watches one pull request from push to ready when its provider has an authorized watcher. Otherwise it reports current checks, merge state, and review threads as a snapshot. On GitHub, it can also triage open PRs by tier (`pr-autofix`) and fix CI and review threads before merging.

## When to use it

- You pushed a PR and want it carried through CI and review.
- You want to be told when the PR is ready, not to check on it.
- You want open PRs triaged and worked in bulk: land-ready first, then CI fixes, then review threads (`pr-autofix`).
- You want one PR on your current branch fixed through to merge (`autofix this pr`).
- You want periodic triage that never arms auto-merge and never merges. Say `monitor open prs` for that mode. Fixes and replies still run. The `pr-autofix` and `autofix this pr` forms can merge or turn on auto-merge.
- Trigger phrases: `babysit this PR`, `watch this PR`, `monitor this PR until green`, `wait for checks`, `wait for ci`, `pr-autofix`, `autofix this pr`, `monitor open prs`, `auto-merge ready prs`, `address pr feedback`.

## When not to use it

- You want to run the quality axes before pushing: use [`review`](review.md#pre-push-quality-gate) instead.
- You want to reply to review threads: use [`pr-comment-responder`](pr-comment-responder.md). `pr-babysit` calls it for you.

## Quick start

In Claude Code, after a plugin install, run:

```text
/project-toolkit:pr-babysit 1234 --until ready
```

In a Claude Code session inside a checkout of this repository, drop the prefix: `/pr-babysit 1234 --until ready`. In GitHub Copilot CLI, name the skill with a slash in your prompt, such as `Use the /pr-babysit skill to ...`.

The argument is a PR number or URL. `--until` is `ready` (default), `green`, or `any-change`.

For many PRs, name the operation:

```text
/project-toolkit:pr-babysit pr-autofix
```

The skill triages every open PR. For each PR it classifies a tier, checks the live state, acts, and reports. It stops and hands the PR to a human when a gate says so. To work one PR, check out its branch and name `autofix this pr`: `/project-toolkit:pr-babysit autofix this pr`. The route takes the current branch's open PR. The reference reads no PR number, so a number after `pr-autofix` does not narrow the run. In a checkout of this repository, drop the prefix: `/pr-babysit pr-autofix`. The skill reads [`references/pr-autofix.md`](../../src/claude/skills/pr-babysit/references/pr-autofix.md) in full before it acts.

## What you get

When the PR is ready, the skill says so. It merges only if you asked it to. It sends no "still waiting" messages between events.

The watcher, `pr_wait.py`, prints one line per real event and nothing else on stdout. The event words are `head`, `check`, `green`, `comment`, `review`, `thread`, `activity`, `base`, `merge-state`, `ready`, `blocked`, `merged`, `closed`, and `unreachable`.

| Exit | Meaning | Next step |
| --- | --- | --- |
| `0` | The `--until` condition is met, or the PR merged | Recheck the merge gate on the current head |
| `1` | A new blocker: a failed or missing required check, DIRTY, closed, or (for `ready`) unresolved threads, BEHIND, draft, or a review requirement | Act, push, start the watcher again |
| `2` | Bad input, another watcher on this PR, `gh` not on PATH, or a bad `why_pr_blocked.py` payload | Fix the input. Do not start a second watcher. |
| `3` | The PR does not exist (a `not found:` line, never retried), or GitHub was unreachable for 10 polls in a row | Fix the PR number. For an outage, check the rate limit, then start again. |
| `4` | `gh` is not authenticated | Sign in to `gh`, then start again |

### Several PRs (`pr-autofix`)

Each PR ends in one outcome: fixed and merged (or armed for auto-merge), handed to a human with a reason, or skipped. The skill sorts PRs into tiers using `test_pr_merge_ready.py`.

| Tier or state | Meaning | Action |
| --- | --- | --- |
| `T1` | Mergeable (`CLEAN`, `HAS_HOOKS`, or `UNSTABLE` with disposed non-required failures), targets the default branch | Merge by the path for its `mergeStateStatus` |
| `T2` | CI failures only | Fix CI, verify required checks pass |
| `T3` | Unresolved threads only | Walk the thread lifecycle, then merge |
| `T4` | CI failures and threads | Fix CI first, then the threads |
| `T5` | Bot-authored PR with failures or threads | Handed to a human |
| `BEHIND` | Branch behind the base, only while the ruleset requires up-to-date branches | Update the branch, then reclassify |
| `BLOCKED` | Waiting on an outside gate, with no failure or thread | Run the stale bot review detector, then wait |
| `DIRTY` | Merge conflict | Resolve with the [`merge-resolver`](merge-resolver.md) skill or agent, then reclassify |
| `SKIP` | Draft, merged, or closed | No action |
| `UNSUPPORTED` | A `mergeStateStatus` with no verified merge path | Disarm auto-merge, hand to a human |
| `STACKED` | Would be `T1` but targets a non-default branch | Disarm auto-merge, hand to a human |

A PR is ready to merge only when all four conditions hold:

1. No merge conflict with `main` (`mergeStateStatus` is not `DIRTY`). Being behind `main` does not count against it.
2. All required checks pass.
3. Every conversation is read, triaged, solved if blocking, replied to with a course of action, and resolved.
4. `mergeStateStatus` is `CLEAN` or `HAS_HOOKS`, or `UNSTABLE` with documented non-required failures.

`CanMerge=True` from `test_pr_merge_ready.py` is one input, not the decision.

The merge path depends on state:

| `mergeStateStatus` | Path |
| --- | --- |
| `CLEAN` or `HAS_HOOKS` | `set_pr_auto_merge.py --enable`, then `merge_pr.py --strategy squash` if GitHub rejects an already-clean PR |
| `UNSTABLE` with documented non-required failures | `merge_pr.py --strategy squash` |

> [!WARNING]
> After every merge the skill lands, it reads [`references/post-merge-cleanup.md`](../../src/claude/skills/pr-babysit/references/post-merge-cleanup.md) before it removes the PR worktree or deletes the local branch.

## Advanced use

### Phases

1. Handle what exists now: fix real failures and work threads with `pr-comment-responder`.
2. Wait for the next event with one watcher.
3. Act on each event with a fix, a written reason, or no action. Then wait again.

### Watcher choices

The commands below are for GitHub. For another provider, use its authorized
watcher when requested and available; otherwise return a snapshot. An
explicit dry run or read-only request returns a snapshot on any provider,
without starting a watcher or writing.

- In T3 Code, call `watch_pull_request` with the full PR URL and end your turn. Only the thread that owns the PR watches it. Call `unwatch_pull_request` before you hand off. The tool reports conflicts, not BEHIND, so check BEHIND yourself.
- On other hosts, run `pr_wait.py` under the host's background-run tool. In Claude Code that is `Monitor` with `timeout_ms: 1800000`. On a host that cannot stream lines, use `--until any-change` so each event ends the run.
- Never write your own `sleep` loop. Never run two watchers on one PR.

### `--until` modes

| Mode | Exits when |
| --- | --- |
| `ready` | Required checks pass, no unresolved thread, no required or changes-requested review, and the branch is not BEHIND, DIRTY, or a draft. It also waits 3 minutes after it first sees a head. |
| `green` | Required checks pass. |
| `any-change` | Same rules as `ready`, but it also exits on the first event. |

A required check counts as never reported only 45 minutes after the watcher first saw the head. A blocker only a person can clear exits 1 once. The restarted watcher then waits for it quietly. State is kept per PR for 6 hours.

### Script

Run this from the root of a checkout of this repository:

```bash
uv run python .claude/skills/pr-babysit/scripts/pr_wait.py --help
```

Flags: `pr` (positional), `--repo OWNER/NAME`, `--until {ready,green,any-change}`, `--interval SECONDS` (default 30, floor 10). Between reads it waits on `gh event listen` when gh is 2.105.0 or later and the account has GitHub Event Streams access, and wakes at the next review, push, merge conflict, finished check suite, or state change. Otherwise it sleeps `--interval`. Output and exit codes match on both paths. A `pr-event-wait:` line on stderr names the mode and why listening stopped, and `AI_AGENTS_PR_EVENT_LISTEN=0` forces the sleep. The skill also ships `pr_wait_activity.py` and `pr_wait_state.py` as helpers for the watcher.

### Merging

The merge gate is the [`github`](github.md) skill's `test_pr_merge_ready.py` on the latest head. A watcher exit 0 is the cue to run it, not a pass. Merge only when you asked for it. Never merge when the PR is BEHIND or DIRTY. Update with `update_pr_branch.py` or merge the base locally. Never force-push a shared branch.

### Reviews and scope

Act only on checks and comments newer than the latest push. Verify each bot finding against the source. Rerun infrastructure flakes with `rerun_failed_jobs.py`. Decline low-value fixes with a written reason and list them as follow-ups, so the PR stays the size your goal needs. Never wait for advisory bots.

### Rate limits

GraphQL and REST have separate budgets. Read the remaining budget with the `github` skill before you watch again. Never guess a reset time.

The watcher reads the newest 100 review threads. On a PR with more, it says so once. Read every thread with `pr-comment-responder` before you call the PR ready.

### pr-autofix: Permissions and invocation

The retired `pr-autofix` skill pre-approved Bash, Read, Edit, Write, Skill, and four GitHub MCP reads. `pr-babysit` declares no tool grant, so the session's own permissions decide each tool. An unattended run can stop on a permission prompt. If the session denies a tool, the procedure stops work on that PR and reports the tool. The `/project-toolkit:pr-autofix` slash form is gone. Use `/project-toolkit:pr-babysit pr-autofix`.

### pr-autofix: Gates that run before any change

1. **Transport preflight** (phase 0). It runs `check_github_transport.py` once. `Transport: gh` continues. `Transport: gh_unusable` continues in MCP mode, where the readiness, round-cap, and triage scripts have no MCP equivalent and their verdicts are derived by hand and recorded as derived. Exit 3 means stop and retry later. Exit 4 means a credential fault: stop and report it.
2. **Live-state gate.** `check_pr_live_state.py` returns `Data.action` of `ACT` or `SKIP`. `SKIP` is binding: no push, no auto-merge, no `merge_pr.py`. The gate captures the head SHA, base ref, and base SHA.
3. **Late live-state wrapper.** Every mutation (base refresh, merge, rebase, push, auto-merge change, thread reply or resolve, direct merge) runs through `run_pr_mutation_if_live`. It re-queries GitHub just before the command and compares against the captured identity. Exit 75 means it skipped the mutation.
4. **Auto-merge disarm gate.** If auto-merge is armed and the PR is not provably `T1` (including a `T1` whose `fetched_pages_complete` was not boolean `true`), the skill runs `set_pr_auto_merge.py --disable` before any push.
5. **Round-cap circuit breaker** (`T3` and `T4` only). `check_pr_round_cap.py` returns `ACT` or `ESCALATE`. Defaults are 5 rounds and 4 hours. Override them with `--max-rounds`, `--max-hours`, `PR_AUTOFIX_MAX_ROUNDS`, or `PR_AUTOFIX_MAX_ROUND_HOURS`. On `ESCALATE` the script posts its own PR comment and the loop stops. A maintainer restarts it with a `/pr-autofix continue` comment, or by running the script with `--reset`. The disarm gate runs before the breaker so an escalated PR is never left with auto-merge armed.

An author the skill cannot classify is treated as a bot (fail closed), so it does not enter the unattended loop.

### pr-autofix: CI failure triage

For each failing check, run `triage_red_check.py --check-name "<name>" --pull-request <n>` before reading any log.

| Verdict | Exit | Meaning |
| --- | --- | --- |
| `RED_ON_MAIN` | 1 | Inherited from `main`. Cite the `EvidenceUrl`, do not debug the PR |
| `GREEN_ON_MAIN` | 0 | The PR introduced it. Read the logs |
| `PR_ONLY` | 3 | The check never reports on `main`. Read the PR run |
| `CANCELLED_ON_MAIN` | 3 | No completed evidence on `main`. Rerun the `EvidenceRunId` run |
| `UNKNOWN` | 3 | Probe failure, never evidence of green |
| `Error.Type` `NotFound` | 3 | The branch was not found. Fix `--branch`, do not rerun |

### pr-autofix: Stale bot review

A PR can stay `BLOCKED` after every thread is resolved because a bot holds an old `CHANGES_REQUESTED` review. Run `detect_stale_bot_review.py` on such a PR. It posts nothing and returns a `Data.verdict`.

| Verdict | Action |
| --- | --- |
| `NO_BOT_CHANGES_REQUESTED` | The block is another outside gate. Stop |
| `NOT_READY` | Finish the open work listed in `Data.reasons`, then run it again |
| `FRESH_CHANGES_REQUESTED` | Address the findings through the thread lifecycle |
| `REQUEST_REREVIEW` | Post each bot's `rereview_trigger` once per head SHA, then run it again |
| `DISMISSAL_HANDOFF` | Give `Data.handoff` to a human verbatim and stop |

The skill never dismisses a review. A nonzero exit is an unknown, never a verdict.

### pr-autofix: Force-push safety

Before any push, `git rev-parse "refs/heads/$BRANCH"` must match the PR's expected `head.sha`. A force-push needs explicit user authorization and an SHA-pinned lease: `--force-with-lease="refs/heads/${BRANCH}:${EXPECTED_REMOTE_SHA}"` with `FORCE_PUSH_OK=1`. A bare `--force-with-lease` is not allowed. It reads a tracking ref that any `git fetch` can advance. The skill never skips git hooks.

### pr-autofix: Completion gate

`run_completion_gate.py` runs after threads resolve and CI passes. Its exit codes:

| Exit | Meaning |
| --- | --- |
| 0 | All criteria passed |
| 1 | A criterion failed |
| 2 | Config error, including a `pr-review-config.yaml` that diverges from or is absent at `origin/main` |
| 3 | No payload: trust verification was impossible. With `verdict: unknown`: the session refuses GitHub, so check the rows in `unknown_criteria` by hand |

Do not retry exit 2 or exit 3. Do not pass `--approve-untrusted-config` autonomously. A human reads the surfaced diff first, and the flag cannot override an exit-3 halt.

### pr-autofix: Scripts

The PR scripts ship with the `github` skill. From the root of a checkout of this repository:

```bash
uv run python .claude/skills/github/scripts/pr/check_pr_round_cap.py --help
uv run python .claude/skills/github/scripts/pr/detect_stale_bot_review.py --help
```

`check_pr_round_cap.py` takes `--pull-request`, `--max-rounds`, `--max-hours`, `--reset`, `--worktree`, `--dry-run`, and `--output-format`. `detect_stale_bot_review.py` takes `--pull-request` and `--output-format`. The other scripts the skill calls are `test_pr_merge_ready.py`, `check_pr_live_state.py`, `get_pr_context.py`, `set_pr_auto_merge.py`, `merge_pr.py`, `add_pr_review_thread_reply.py`, `triage_red_check.py`, and `run_completion_gate.py`.

### pr-autofix: References

The whole procedure is [`references/pr-autofix.md`](../../src/claude/skills/pr-babysit/references/pr-autofix.md). Read it in full before any action. Three more procedures load on demand from `references/`:

- `post-merge-cleanup.md`: worktree and branch removal after a merge.
- `merge-check-exit-codes.md`: the `test_pr_merged.py` exit-code contract. Branch on its JSON `merged` field, not the exit code.
- `extension-points.md`: read it when you change the tier set, merge-state rows, round budget, or concurrency boundary.

## Where it runs

| Host | Available |
| --- | --- |
| Claude Code | Yes |
| GitHub Copilot CLI | Yes |
| Codex | Yes |
| Cursor | Yes |
| Muse | Yes |

On Muse Code, which documents no background shell tool, the watcher runs as one long foreground call.

## Related

- [`pr-comment-responder`](pr-comment-responder.md): owns thread replies and resolution, answers comments, and gives a completion verdict. It redirects a red check with no review comments to `pr-autofix`.
- [`review`](review.md#pre-push-quality-gate): run the quality axes before you push.
- [`merge-resolver`](merge-resolver.md): resolve a real merge conflict on a `DIRTY` PR.
- [`github`](github.md): provides the merge gate and rerun scripts.
- Source: [`SKILL.md`](../../src/claude/skills/pr-babysit/SKILL.md)
- Procedure for many PRs: [`references/pr-autofix.md`](../../src/claude/skills/pr-babysit/references/pr-autofix.md)
- Reference: [`post-merge-cleanup.md`](../../src/claude/skills/pr-babysit/references/post-merge-cleanup.md)
- How to call skills on each host: [Call agents and skills](../call-agents-and-skills.md)
