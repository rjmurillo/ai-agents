---
id: ADR-114
status: accepted
date: 2026-11-26
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
review-by: 2027-04-03
---

# ADR-114: Agent Workflows Run Only After Approval and Never Block Merges

## Context

Ten workflows call a model or an agent, and `claude.yml` answers `@claude` mentions with one, and they start on pull request events, schedules, issue labels, or dispatch with no person in the loop. The readiness check also lets their results hold a merge: `test_pr_merge_ready.py` blocks a failed non-required check that has no disposition (issue #4902), and with `--include-non-required` it blocks a waiting or pending one too. The owner set the policy that no agent workflow starts without approval and none blocks a merge (decisions D4, D6, D8 to D12), and ADR-057 says the `/spec` eval is a blocking CI leg, which conflicts with it.

## Decision

1. **Approval before running, one environment per provider.** Every job that calls a model declares the environment for the provider whose secret it reads: `agent-claude`, `agent-copilot`, `agent-codex`, or `agent-droid`. Each environment has required reviewers, so a run waits for a reviewer before the job starts, and each holds only its own provider's secrets. A job takes one environment, so these jobs swap `environment: bot-secrets` for their provider environment. The first version of this ADR used a single `agent-approval` environment. The owner replaced it with per-provider environments so each key lives in one place and a job can read only the key it needs. No workflow uses `agent-approval` now. The `bot-secrets` environment holds 0 secrets and 0 variables (Environments API, 2026-10-02), so the swap moves no secret or variable. A comment in `ai-spec-validation.yml` once said the job "holds an environment secret". That comment predated the API check and was stale, and this change rewords it.

2. **Eleven workflows are in scope.** Gated jobs (amended 2026-10-08, issue #6069):

   | Workflow | Gated job | Environment | Model call |
   |----------|-----------|-------------|------------|
   | `ai-spec-validation.yml` | `validate-spec` | `agent-claude` | `.github/actions/ai-review` with `ANTHROPIC_API_KEY` |
   | `slash-command-quality.yml` | `validate-slash-commands` | `agent-claude` | `ANTHROPIC_API_KEY`, `scripts/eval/eval-prompt-change.py` |
   | `post-pr-retrospective.yml` | `retrospective` | `agent-claude` | `anthropics/claude-code-action` with `CLAUDE_CODE_OAUTH_TOKEN` |
   | `software-engineering-library-activation.yml` | `activation-gate` | `agent-claude` | `ANTHROPIC_API_KEY` |
   | `skill-overlap-eval.yml` | `run-eval` | `agent-claude` | `ANTHROPIC_API_KEY` |
   | `ai-metrics-analysis.yml` | `analyze-metrics` | `agent-claude` | `.github/actions/ai-review` with `ANTHROPIC_API_KEY` |
   | `pr-maintenance.yml` | `process-prs` | `agent-claude` | `.github/actions/ai-review` with `ANTHROPIC_API_KEY` |
   | `artifact-insight-scanner.yml` | `scan-artifacts` | `agent-claude` | `.github/actions/ai-review` with `ANTHROPIC_API_KEY` |
   | `copilot-context-synthesis.yml` | `synthesize-single`, `sweep-missed` | `agent-copilot` | assigns the issue to the Copilot agent after synthesizing context |
   | `claude.yml` | `claude-response` | `agent-claude` | `anthropics/claude-code-action` with `CLAUDE_CODE_OAUTH_TOKEN` |
   | `plugin-cli-smoke.yml` | `smoke` (matrix `cli` x `os`) | `agent-${{ matrix.cli }}` | each leg runs one CLI through `tests/e2e/test_cli_hook_e2e.py` and `tests/e2e/test_plugin_load_smoke.py`, with only that CLI's key: `CLAUDE_CODE_OAUTH_TOKEN` or `COPILOT_GITHUB_TOKEN` |

   The smoke job was one leg per OS that ran both CLIs with both keys. A job takes one environment, so the matrix now splits by CLI and each leg gets one provider's key. On 2026-10-08 the three `ai-review` callers moved from Copilot to Claude, and the nightly smoke became the pull request workflow `plugin-cli-smoke.yml` (Decision 13). Its `smoke-codex` job installs the Claude plugin into Codex and reads the model-visible prompt with `codex debug prompt-input`. That makes no model call and reads no key, so it declares no environment and needs no approval. No workflow calls Droid yet. Its environment exists so a future job has a scoped key from the start.

   Jobs in those workflows that call no model keep their existing environment.

3. **`claude.yml` is approval-gated too.** Its `claude-response` job runs in `agent-claude`, which has required reviewers, so each `@claude` reply waits for a click. The first version of this ADR excluded `claude.yml` because an approval click per reply defeats its interactive purpose. The owner reversed that on 2026-10-07: no agent run starts without approval. The workflow keeps its own authorization check (`check-authorization`, `tests/workflows/test_claude_authorization.py`), which still runs before the job asks for approval. The approval controls spend, not prompt injection: the approval screen shows the job, not the comment or pull request text that drives the agent. A reviewer reads the triggering event before approving. `claude.yml` triggers on `pull_request`, so its check appears on pull requests. A rejected or timed-out approval would leave a failed non-required check, which blocks under issue #4902. `claude.yml` is therefore added to `advisory_agent_workflows`. The list works per file, so a failure of its `check-authorization` job is also non-blocking. Review of the workflow diff is the control, as for the other listed files.

4. **Checks are advisory, identified by workflow file.** A non-required check is exempt from blocking only when its CheckRun belongs to a listed workflow file. The identity is read from `checkSuite.workflowRun.workflow.resourcePath`, which maps to `.github/workflows/<file>`. The GraphQL `Workflow` type has no `path` field (introspected 2026-10-02: `createdAt`, `databaseId`, `id`, `name`, `resourcePath`, `runs`, `state`, `updatedAt`, `url`). A check name is free text any workflow can reuse, so a name list lets an unrelated check borrow a listed name. The resource path must also match the pull request's own repository. Both GraphQL queries select the field, including the pagination query, and a test pins that.

5. **The list is `advisory_agent_workflows` in `.claude/skills/pr-comment-responder/pr-review-config.yaml`.** Each entry has `path`, `reason`, and `owner` (`rjmurillo`). It holds the five gated workflows that trigger on `pull_request`: `ai-spec-validation.yml`, `slash-command-quality.yml`, `post-pr-retrospective.yml`, `software-engineering-library-activation.yml`, and `claude.yml` (Decision 3). `plugin-cli-smoke.yml` also triggers on `pull_request` and is gated, but it is not listed, because it blocks by design (Decision 13). (Note 2026-11-26: superseded. The 2026-11-05 amendment lists `plugin-cli-smoke.yml`, so the readiness check no longer blocks on it. The list holds seven entries on 2026-11-26.) The other five are gated but not listed. Their triggers are schedule, issue label, or dispatch only. A scheduled run attaches to the default branch and posts no check on a pull request. A `workflow_dispatch` run on a pull request branch is different: GitHub attaches check runs to the commit, so such a run is expected to appear in that pull request's rollup (expected from the commit-scoped check model, not observed here). If that run fails, its non-required check blocks until a disposition covers it. The owner chose the pruned list and accepts this residual. Trigger to revisit: the first dispatch of an unlisted agent workflow on a pull request branch.

6. **The list is read from the trusted ref.** `test_pr_merge_ready.py` runs `git show origin/main:<config>` and never reads the work tree, so a pull request that edits its copy cannot exempt its own failing check (CWE-829). When the ref or the list cannot be read (absent ref, shallow clone without the ref, parse error, no git), the reader returns an empty list and prints a stderr warning naming the reason. Empty means every check keeps its normal verdict. The reader skips the load when `ignore_ci` is set. The completion gate's criterion command names `test_pr_merge_ready.py`, so the gate byte-compares that script against the trusted ref before it runs (dispatched-file trust, ADR-059). A direct run of the script from a pull request tree, outside the gate, is not covered. Trigger to revisit: the first exemption-related incident.

7. **Precedence.** A check the branch ruleset requires stays blocking even when its workflow is listed. The reader uses GitHub's `isRequired` field. A StatusContext row has no workflow run, so it stays blocking. A name shared by a listed and an unlisted row is not exempt. `why_pr_blocked.py` reports required checks only and never reports a non-required one, so it already agrees with the exemption and needs no shared helper. A test pins both halves.

8. **Failed is non-blocking by design.** For a listed workflow, a check that is waiting, queued, pending, in progress, skipped, cancelled, timed out, or failed never blocks `CanMerge`. An agent verdict is advisory, and a reviewer reads it.

9. **`merge_group` leaves `ai-spec-validation.yml`.** Approval cannot happen inside a merge-queue run, and `validate-spec` was the only job the trigger fed. The `if:` term stays as a guard. The ADR-101 line references to this file (`:102`, `:97-102`) were already stale before this change: the `if:` that holds `always()` sits at line 87 on `main`.

10. **The gate is not a trust boundary.** ADR-101:269 states that a stanza on a job in a head-defined workflow contains nothing: the pull request can delete the stanza and request the repository-level secret directly. It also rejects an environment with required reviewers as the fix, because it reintroduces a human decision on every pull request. This ADR overrides that rejection for spend control only, by owner decision. The provider environments are repository configuration, which is plane P2 in ADR-101. The `environment:` line in a workflow is P0 content a writer can edit. The gate binds only when the model secrets are scoped to the environment. Then a job that deletes the stanza receives no secret, and a job that keeps it waits for a reviewer. `copilot-context-synthesis.yml` reads no provider secret, only `GITHUB_TOKEN`, so its gate rests on the stanza alone: a branch edit that deletes the stanza runs it without approval.

11. **Owner actions and their state.** The gate binds only when each model secret is scoped to its environment. State on 2026-10-07, read from the Environments and Actions secrets APIs:
    1. Done. `agent-claude`, `agent-copilot`, `agent-codex`, and `agent-droid` exist, each with required reviewer `rjmurillo`. "Prevent self-review" is off: the owner is the only reviewer, and with it on, no run the owner starts could be approved. Trigger to revisit: a second reviewer is added.
    2. Done. Secrets: `agent-claude` holds `ANTHROPIC_API_KEY` and `CLAUDE_CODE_OAUTH_TOKEN`, `agent-copilot` holds `COPILOT_GITHUB_TOKEN`, `agent-codex` holds `OPENAI_API_KEY`, and `agent-droid` holds `FACTORY_API_KEY`. The names follow each vendor's documented variable.
    3. Done. The repository-level `ANTHROPIC_API_KEY` is deleted.
    4. Done. The owner decided on 2026-11-06 (issue #6143) to delete the repository-level `SMOKE_ANTHROPIC_API_KEY` and `FACTORY_API_KEY`. Reads on 2026-11-07 (about 05:04Z, after the deletion; the deletion time itself is not recorded): the Actions repository-secrets API lists 1 secret, `TRUNK_API_TOKEN`, a repository-level secret that is not a model credential and is not behind the gate. The Dependabot secret store lists 0. The repository is user-owned, so the organization-secrets endpoint returns 422 and no organization secret applies. The environments API lists only `agent-claude`, `agent-codex`, `agent-copilot`, and `agent-droid`, each with required reviewer `rjmurillo`. The environment-secrets API shows `agent-claude` with `ANTHROPIC_API_KEY` and `CLAUDE_CODE_OAUTH_TOKEN`, `agent-copilot` with `COPILOT_GITHUB_TOKEN`, `agent-codex` with `OPENAI_API_KEY`, and `agent-droid` with `FACTORY_API_KEY`. `git grep -e FACTORY_API_KEY -e SMOKE_ANTHROPIC_API_KEY -- .github` at `61764b4065` (2026-11-07) finds no match, and `git grep -i droid -- .github` finds none either, so no workflow reads the `agent-droid` copy today. With that state, a job that deletes the `environment:` line receives no model credential, and a job that keeps it waits for the reviewer. This closes issue #6143 acceptance criterion 1, subject to the residual self-approval path in item 7. It does not change item 10: the gate is spend control, not a trust boundary. `copilot-context-synthesis.yml` still rests on its stanza alone. The 2026-11-06 amendment below records this item as open on that date and done on 2026-11-07.
    5. Retired 2026-11-06 (owner decision, issue #4607). No workflow file reads `BOT_PAT` any more; jobs use the per-run `github.token`. The text that follows is the state on 2026-10-07. `BOT_PAT` appears in no environment and not in the repository secret list. `validate-spec`, `analyze-metrics`, `scan-artifacts`, and `process-prs` read it, so they run with an empty value until it exists. This was already true before this change. (History) Split it into a model-only token for `ai-review` and the tokens that act on pull requests, and scope the model token to its environment.
    6. Done. The owner deleted `agent-approval` on 2026-10-08. A Post-PR Retrospective run from #6196 was still waiting on it, so GitHub recreated it with no protection rules (deployment record on `fix/6181-copilot-quota-timeout`, 2026-10-08T07:36:34Z, the time that run ended). The first delete therefore did not hold, and a second delete held (Environments API returns 404). Lesson: before deleting an environment, check `pending_deployments` on every waiting run.
    7. Residual. The owner is the only reviewer and self-review is allowed, so any process holding the owner's token can approve its own pending deployment through the REST API (`pending_deployments`). An agent that runs with that token can therefore start and approve a gated job with no human act. Claude Code now denies `Bash(gh api *pending_deployments*)` in `templates/hooks/settings.tmpl`, and `tests/test_action_tier_deny_rules.py` pins it. That only slows this, because other spellings exist: `curl` to the REST endpoint and the GraphQL `approveDeployments` mutation. ADR-112 records them as gap G11. Codex and Copilot CLI cannot express the rule. Codex `prefix_rule` matches leading arguments only, and the path that names the run is one argument (developers.openai.com/codex/rules, read 2026-10-08). Copilot CLI has no deny list in its config, and its `--deny-tool` flag matches a command prefix. A pre-tool-use hook could match the path in all three harnesses, but a new per-call hook needs its own review under ADR-085. The job `GITHUB_TOKEN` in `claude.yml` holds `actions: write`. Whether that token can approve a deployment is unknown. Trigger to revisit: a second reviewer is added, self-review is turned off, or an agent approves a deployment.
    8. Open (2026-10-08). After this change merges, dispatch `plugin-cli-smoke.yml` once on `main` (it needs an approval), and after `CLI Smoke Result` reports there, add it to the `main` branch ruleset as a required check. Pull requests opened before the merge get no result until their next push. Adding it earlier leaves every open pull request waiting on a check no workflow produces. Until it is added, the readiness check blocks on a failed result, but GitHub auto-merge does not, so a Renovate CLI pin bump can merge before its smoke is approved. (Note 2026-11-26: withdrawn by the 2026-11-05 amendment. `CLI Smoke Result` is not a required context on `main`, per `get_branch_protection.py` on 2026-11-26.)
    9. Accepted gap (D26, 2026-10-08). Run 37583525191 (2026-10-07) shows the Claude smoke legs failing with "Credit balance is too low" on `ANTHROPIC_API_KEY`. The owner will not always fund provider keys. The `ai-review` jobs and other `ANTHROPIC_API_KEY` readers are advisory, so an unfunded key produces a failed advisory run and never blocks a merge. The smoke uses `CLAUDE_CODE_OAUTH_TOKEN` and tolerates exhausted credit under Decision 13 item 4.

12. **An unprotected environment fails silently.** GitHub's documentation says "Running a workflow that references an environment that does not exist will create an environment with the referenced name" (docs.github.com, "Managing environments for deployment", read 2026-10-07). The created environment has no required reviewers. PR #6131 observed this: `agent-approval` first appeared with no protection rules. Then runs are unapproved and their checks still never block, so nothing signals the gap. Residual spend actors even when the environments are protected: a writer who edits a workflow on a branch, and a writer who dispatches a workflow. A writer can also point a branch job at any unprotected environment, which matters only when that environment holds a secret. As of 2026-10-08 the environments are `agent-claude`, `agent-codex`, `agent-copilot`, and `agent-droid` (required reviewers, provider secrets), and `bot-secrets`, `copilot`, and `vendor-provenance` (no reviewers, 0 secrets). `agent-approval` is deleted.

13. **The plugin CLI smoke blocks merges (amended 2026-10-08, issue #6069).** This is the one exception to "never block". It is deterministic load evidence, not an agent's judgment: it checks that the plugin, hooks, and skills load in each CLI. A later check that asks a model to judge a change cannot cite it as precedent. The owner decided this smoke must gate pull requests, because nobody read the nightly run (decisions D20 to D26 in the debate log, round 5). (Note 2026-11-26: this heading and lead sentence are superseded. The 2026-11-05 amendment made the smoke advisory, so it is no longer an exception and does not gate pull requests.)
    1. `plugin-cli-smoke.yml` runs on pull requests that change a path in `scripts/validation/cli_smoke_paths.py`. The list includes the workflow and every script it runs. `lefthook.yml` mirrors the list for the pre-push hooks, and `tests/validation/test_cli_smoke_paths.py` fails when they drift. The filter, the trusted-context gate, the skip gate, and the result reporter run from the pull request's base commit, so a pull request cannot edit the scripts that judge it. The workflow YAML itself still comes from the pull request, because `pull_request` runs the head's workflow. A pull request that edits the YAML can therefore skip the smoke. Review of the workflow diff is the control, as Decision 10 already states for the environment stanza. Base-commit execution has a landing cost. The pull request that first adds these scripts, or adds a flag the workflow then passes, runs against a base that lacks them, so its own result fails. A manual dispatch is trusted only on `main`, because the trust gate refuses any other ref, so no CI run can prove the legs before the first landing. Proof before merge is the local smoke for each CLI. The first CI proof is a dispatch on `main` right after merge. The first landing needs an owner-approved disposition or an owner merge. A later flag change lands in two pull requests: the script first, then the workflow that uses it.
    2. Legs: Claude and Copilot on Ubuntu, macOS, and Windows in `agent-${{ matrix.cli }}`, and Codex on the same three OS with no environment. Each Claude and Copilot leg waits for a reviewer before it spends anything. The Codex leg covers plugin and skill load only. Codex runs no hook or agent check, because `src/codex/` ships only `lib/`, `plugin.json`, and `skills/`, with no hooks directory, and Codex exposes no plugin agents. (2026-11-04: the earlier reason, that `src/claude/hooks/hooks.json` ships no hooks, no longer holds. It now registers the advisory Stop group `plugin-stop-1-reflect_nudge`. The Codex decision is unchanged.)
    3. `CLI Smoke Result` passes when no smoke path changed. Otherwise it fails unless every leg passed. A rejected approval, a cancelled leg, a fork pull request, or an unmarked skipped test fails it. An approval that is never given leaves the legs waiting until the environment's wait limit ends them (INFERRED from GitHub's default 30-day wait, not observed here), and the result stays pending until then. Each push cancels the previous run, including legs still waiting for approval, so approval applies to the latest commit only. A re-run reuses the original event, including its base commit. The result job runs on `!cancelled()`, the repository's aggregator convention, so a newer push does not leave a red check on an older commit. The cost: a writer who manually cancels the latest run leaves the result skipped, and GitHub treats a skipped required check as passing. Cancelling a run needs write access, which can already edit the workflow, so this is the same residual as Decision 10. (Note 2026-11-26: this residual is moot. `CLI Smoke Result` was never a required check, per the 2026-11-05 amendment.)
    4. Budgets run out, and the owner accepts the gap (D25, D26). Each leg must pass a zero-token load check that never skips: `claude plugin list` and `plugin details`, `copilot skill list --json`, and `codex debug prompt-input`. Checks that need a prompt still run. When an exhausted quota or credit balance blocks one, it skips with a marker, and the skip gate reports it without failing. Missing, expired, or rejected credentials still fail. A Copilot rate limit still fails, and a re-run clears it. Claude reports a usage limit and a rate limit with the same 429 message, so a Claude 429 counts as exhausted quota.
    5. The workflow is not in `advisory_agent_workflows`, so the readiness check blocks on a failed result (issue #4902). It blocks on a waiting result only with `--include-non-required`. A `dispositions.json` entry can still exempt a failed result, as for any non-required check. GitHub auto-merge waits only for checks in the branch ruleset, so the owner adds `CLI Smoke Result` there (Decision 11 item 8). (Note 2026-11-26: superseded. The 2026-11-05 amendment lists the workflow, so the readiness check does not block on a failed or waiting result, and item 8 is withdrawn.)
    6. Cost: every push to a pull request that changes a smoke path needs a fresh approval click. About one in four recent `main` commits touched a smoke path (15 of the last 60 first-parent commits on `main`, counted by the round 5 high-level-advisor seat on 2026-10-08 against the path list). The deny rule in Decision 11 item 7 slows an agent that tries to approve its own deployment but does not stop every spelling, so an agent's pull request is expected to wait for the owner. Trigger to revisit: plugin pull requests need more than three approval clicks on average, a shipped path merges without the smoke because the list missed it, or quota skips hide a regression that later reaches users. (Note 2026-11-26: since the 2026-11-05 amendment the approval wait holds the smoke run, not the merge. The triggers are unchanged. A shipped path the list misses still means the smoke never runs on that change.)

## Deferred Items

| Item | Why deferred | Trigger to revisit |
|------|--------------|--------------------|
| In-repo probe that each provider environment has required reviewers | Reading protection rules needs an admin-scoped token. CI has none. | An admin-scoped CI token exists. |
| Registry expiry for the list, and merging it into `dispositions.json` | Five entries with one owner do not need a registry. | The list exceeds 12 entries, or a second consumer of the list appears. |
| Detector for a listed workflow that gains a non-agent job | Review of the workflow diff is the control today. | The gap is accepted explicitly until a trigger below fires. |
| Split agent jobs into dedicated `agent-*.yml` files so a path means "agent only" | Granularity is per file, so a non-agent job added to a listed file becomes non-blocking. | A tenth PR-triggered agent workflow lands. |
| Named owner for dispatching the `/spec` eval on prompt-file diffs | Review is human-only until a regression shows the cost. | The first prompt regression found after merge. |

## Alternatives Considered

| Alternative | Pros | Cons | Verdict |
|-------------|------|------|---------|
| Bare check-name list | Simple to read and test | Any workflow can emit a check with a listed name | Rejected: spoofable |
| Add each check to `dispositions.json` | Reuses an existing registry with expiry | A disposition names a failed check, so waiting and pending checks still block with `--include-non-required`, and entries expire | Rejected for now |
| Keep checks blocking, gate only the start | No change to readiness logic | A run that waits for approval blocks every pull request until someone clicks | Rejected |
| Disable the workflows | No spend | Loses the advisory signal and the scheduled analyses | Rejected |
| Environment approval plus a workflow-path exemption read from the trusted ref | Approval before spend, no block, no spoof by name or branch edit | Needs an owner-maintained environment and environment-scoped secrets | Chosen |

## Prior Art Investigation

### What Currently Exists

- **Environment use:** 16 jobs named `environment: bot-secrets` on `main` before this change. No environment has a branch policy (ADR-101).
- **Non-required failure handling:** `_check_nonrequired_dispositions` in `test_pr_merge_ready.py` (issue #4902).
- **Config trust:** `run_completion_gate.py` byte-compares `pr-review-config.yaml` and each argv file against `origin/main` (ADR-059).

### Why Change Now

The owner set the policy. The readiness check cannot express "never blocks" without an exemption, and ADR-101:269 had rejected approval environments, so the override needs a record.

## Rationale

The exemption is keyed on the workflow file because a check name is free text and a workflow path is not. The list that names the path lives where the completion gate already verifies trust. A check from `pytest.yml` with the job name `Validate Spec Coverage` must still block, and a test pins that case.

Required precedence follows ADR-101: a required context is matched by name in the ruleset, so a listed workflow cannot lower a requirement. Failed is non-blocking because the policy treats every agent verdict as advisory.

## Consequences

### Positive

- With environment-scoped secrets, no job that reads a model key starts without a reviewer click. `copilot-context-synthesis.yml` is the exception named in Decision 10.
- For every agent workflow except `plugin-cli-smoke.yml` (Decision 13), a model outage, a refusal, or a skipped run never holds a merge. (Note 2026-11-26: since the 2026-11-05 amendment this holds for `plugin-cli-smoke.yml` too.)
- A pull request cannot exempt its own failing check by editing the list.

### Negative

- Until the owner actions in Decision 11 were done, repository-level model secrets were a bypass for a job that named them. Item 4 closed that on 2026-11-07: no repository-level model secret remains.
- Every `claude.yml` run waits for a reviewer click, so it is no longer interactive when the owner is away. Runs are more frequent than `@claude` replies: the mention check reads the pull request title and body on `synchronize`, so a pull request whose body mentions `@claude` asks for approval on every push. The last 200 runs (Actions API, 2026-10-07) were 64 `pull_request_review_comment`, 59 `pull_request_review`, 36 `issue_comment`, 24 `pull_request`, and 17 `issues` events. `claude-response` now has a job-level concurrency group with two key families. A comment or review is a person's request, so it is keyed on its own comment or review id and is never replaced by another event. Push, label, assign, and issue events share one key per issue or pull request, with the run ID as the fallback for a dispatch, so a dispatch never coalesces. Prefixes (`comment-`, `review-`, `thread-`) keep an id from colliding with an issue number. GitHub keeps one running job and one pending job per group, and a newer pending job replaces the older one (docs.github.com, "Control the concurrency of workflows and jobs", read 2026-10-08). Whether a job that waits for an environment reviewer holds the running slot or counts as pending is not documented and was not observed here. `cancel-in-progress` is false by owner decision, which departs from the ADR-026 default: a follow-up event must never cut off a Claude run that is already committing or commenting. The group sits on the job, after `check-authorization`, so an event that fails authorization skips the job before it can wait in the group (INFERRED from the `if:`; not observed). The cost on the thread key: a newer pending job cancels the older one with no reply. Any authorized push, `labeled`, `assigned`, or issue event on a thread whose title or body mentions `@claude` shares that key, including label automation and allowlisted bots (`tests/workflows/test_claude_authorization.py`). Comments and reviews are not exposed to this. The cost of the comment and review keys: each distinct request asks for its own approval click. Trigger to revisit: the first observed dropped request, or comment approvals crowd out review. ADR-026 is not amended; this exception is recorded here. `tests/workflows/test_claude_response_concurrency.py` pins the group.
- Every pull request that changes a smoke path waits for a reviewer click before it can merge (Decision 13). The smoke runs nine legs, three of them on macOS. A run waits on two environments, `agent-claude` and `agent-copilot`. One review can approve both, because the pending-deployments review takes a list of environment IDs (REST API, "Workflow runs", read 2026-10-07). The workflow cancels an in-progress run when the same pull request is pushed again, so a push cancels legs still waiting for approval. (Note 2026-11-26: since the 2026-11-05 amendment the click still gates the smoke run, but the pull request can merge without it.)
- While Copilot quota is spent, Copilot hook dispatch and agent tool-limit checks do not run. Only Copilot skill load is proven (Decision 13 item 4).
- Prompt regressions are no longer caught automatically before merge. The `/spec` eval runs only after approval. Review of prompt-file diffs is human-only, with no named owner for dispatching the eval, until the first prompt regression found after merge (ADR-057 Amendment 2026-10-02).
- A pull request that edits a listed workflow file can add a non-agent job there, and that job's failure becomes non-blocking. Review is the control.
- Scheduled workflows now wait for a click. An unattended run stalls until a reviewer approves or the run times out.
- Until this change merges, `origin/main` has no list, the reader warns, and nothing is exempt.

### Neutral

- `claude.yml` keeps its own authorization model, and its environment now carries required reviewers.

## Impact on Dependent Components

| Component | Change |
|-----------|--------|
| Ten workflows and `claude.yml` | Each model job declares its provider environment (`agent-claude` or `agent-copilot`); the smoke matrix splits by CLI |
| `.claude/skills/pr-comment-responder/pr-review-config.yaml` and mirrors | New `advisory_agent_workflows` list, with `claude.yml` added in the follow-up |
| `plugin-cli-smoke.yml`, `scripts/validation/cli_smoke_paths.py`, `lefthook.yml` | Pull request smoke replaces the nightly. One path list feeds CI and pre-push (Decision 13) |
| `.claude/skills/github/scripts/pr/test_pr_merge_ready.py` and mirrors | Reads the list from the trusted ref, exempts by workflow path, both GraphQL queries select `resourcePath` |
| ADR-057 | `/spec` leg is non-blocking and approval-gated |
| `gate-ladder.md`, `docs/COST-GOVERNANCE.md`, `ci-scripts.md`, `spec_extract_refs.py` | Stop describing `Validate Spec Coverage` as blocking or required |

## Reversibility Assessment

| Criterion | Assessment |
|-----------|------------|
| Rollback | Revert the pull requests. The jobs return to `bot-secrets` and the list disappears. `bot-secrets` holds no secrets and the repository-level `ANTHROPIC_API_KEY` is deleted, so the owner must re-create the repository-level secrets in the same step, or every model job runs with an empty key. Decision 11 item 4 deleted `SMOKE_ANTHROPIC_API_KEY` and `FACTORY_API_KEY` on 2026-11-06 or 2026-11-07, and no workflow on `main` reads either, so a rollback of this ADR does not require re-creating them. |
| External dependency | GitHub environments and required reviewers. A change to that feature changes this gate. |
| Partial rollback | Remove one entry to make that workflow's check blocking again, or remove its `environment` line. |
| Decision 13 rollback | Remove `CLI Smoke Result` from the branch ruleset first, or every pull request waits on a check with no producer. Then add `plugin-cli-smoke.yml` to `advisory_agent_workflows` to make it non-blocking, or revert its pull request to restore the nightly schedule. Note 2026-11-26: this row no longer applies; see the 2026-11-05 amendment's Rollback bullet. |

## Amendment 2026-10-11: the vendor-provenance environment is unused

Change: PR #6260 (merge commit 44bc741e4) deleted the Vendor Provenance workflow. It did not delete the `vendor-provenance` environment listed above, and no workflow references that environment now. The decision text above is unchanged.

## Amendment 2026-10-11: spec coverage splits into a deterministic check and a gated review

Change: issue #6182 and SPEC-6182 removed the model calls from `ai-spec-validation.yml`. The decision text above is unchanged. Read it with these facts:

- **Decision 2 table.** The `ai-spec-validation.yml` row now belongs to `ai-spec-review.yml`, gated job `review-spec`, environment `agent-claude`. `validate-spec` declares no environment and reads no secret, including `BOT_PAT` (Decision 11 item 5). Its optional `debounce` dependency also declares no environment now, so no approval can hold the check. The workflow counts in Context and Decision 2 are unchanged: one model caller left the set and one joined it.
- **Decision 5 list.** The list now holds six entries. Five are gated. `ai-spec-validation.yml` is listed without a gate, by owner decision D3 on #6182.
- **Decision 8 rationale.** `Validate Spec Coverage` is now a deterministic verdict from the pull request body. A FAIL stays non-blocking because the owner kept it listed (D3), not because an agent decides it. `review-spec` can still fail on a rejected approval, a timeout, or an outage. Its listing covers those, and the job never fails on a model verdict. An author clears a deterministic FAIL by fixing the acceptance checkboxes in the pull request body. The edit re-runs the check. No disposition is needed.
- **Decision 9.** `merge_group` stays out of both workflows. `review-spec` needs approval, so it cannot run in a queue. Adding the deterministic check to the queue is out of scope.
- **Rollback.** Revert the #6182 pull request. That deletes `ai-spec-review.yml`, restores the model steps to `validate-spec`, removes the new `advisory_agent_workflows` entry, and restores the `bypass-allowlist.json` entries. Re-add the `Validate Spec Coverage` disposition only if the restored model check fails again.

## Amendment 2026-11-05: the plugin CLI smoke is advisory

Change: the owner decided on 2026-11-05 that no critical path may depend on anything AI, including provider credentials or an approval click. The decision text above is unchanged. Read it with these facts:

- **Decision 13.** `plugin-cli-smoke.yml` is now listed in `advisory_agent_workflows`. The readiness check no longer blocks on a failed or waiting `CLI Smoke Result`, because `_exempt_advisory_checks` in `test_pr_merge_ready.py` removes a listed check from both non-required buckets. The workflow still runs, and the check still reports its result. Items 1 to 4 and 6 describe how the workflow runs, and they are unchanged.
- **Superseded text.** Read these as replaced by this amendment: the title's "Except the Plugin CLI Smoke", the Decision 5 sentence that the smoke is not listed, the Decision 13 heading, the Decision 13 lead sentence that calls the smoke the one exception and says it must gate pull requests, Decision 13 item 5, and the Consequences lines on the exception and the reviewer click. The list now holds seven entries, six of them gated.
- **Scope.** `CLI Smoke Result` is one check, so the Codex and Pi legs turn advisory too, although they read no credential. The panel named an alternative: move the zero-token load checks into an ungated job. That work is not part of this amendment.
- **Decision 11 item 8.** Withdrawn. `CLI Smoke Result` is not added to the branch ruleset, and it was never added (ruleset 11104075, read 2026-11-05). A ruleset context would hold a merge on provider credentials and an approval.
- **Rollback.** Remove the `plugin-cli-smoke.yml` entry from `advisory_agent_workflows`. The loader reads the list from `origin/main` and fails closed to an empty list, so a pull request cannot list itself, and the change takes effect once it merges. The readiness check then blocks on a failed result again. GitHub auto-merge still ignores the check, because item 8 stays withdrawn. The Reversibility row for Decision 13 no longer applies, since no ruleset context exists to remove.
- **ADR-071.** Its 2026-10-08 note says `CLI Smoke Result` blocks merge and defers gate policy to Decision 13. Read that note with this amendment.
- **Accepted risk.** A plugin that fails to load in a CLI can now merge. The failed check stays visible on the pull request. The pre-push hooks `hook-anchoring-e2e` and `plugin-load-e2e` run only when matching paths change, on one operating system, so macOS and Windows load failures have no blocking check.

## Amendment 2026-11-06: BOT_PAT is retired

Change: the owner decided on 2026-11-06, on issue #4607, to retire `BOT_PAT`. The decision text above is unchanged except the dated label on item 5. Read it with these facts:

- **Decision 11 item 5.** Retired. `ai-metrics-analysis.yml`, `ai-spec-review.yml`, `artifact-insight-scanner.yml`, `pr-maintenance.yml`, `update-reviewer-stats.yml`, and `.github/actions/ai-review/action.yml` read `github.token` instead. The `bot-pat` action input, the bot identity step, `scripts/ci/check_bot_identity.py`, and the `IDENTITY_TOKEN` wiring are removed. `tests/ci/test_workflow_secret_environment_scope.py` now refuses any `BOT_PAT` read.
- **Accepted trade-off.** Bot attribution is lost, and `GITHUB_TOKEN` writes do not trigger other workflows. ADR-026 Decision 5 is retired by the same decision.
- **Jobs that cannot trigger workflows.** `pr-maintenance.yml` pushes conflict-resolution commits and `update-reviewer-stats.yml` pushes a stats commit. Both pushes now use `github.token`, so they start no workflow runs. A resolved pull request head gets no new required-check run until a human or another trigger pushes. `BOT_PAT` appears in no environment or repository secret list (2026-11-05), so those pushes already carried an empty credential before this change. No replacement credential is added.
- **Pushes `github.token` cannot make.** `GITHUB_TOKEN` cannot push a commit that changes `.github/workflows/**`, and it cannot push to a fork head. A conflict-resolution push on such a pull request is rejected, and the step fails visibly. A human resolves that conflict. The stats commit in `update-reviewer-stats.yml` pushes to the default branch as `github-actions[bot]`. If the branch ruleset rejects it, that daily job fails until the owner adds a bypass or moves the commit to a pull request.
- **Who re-runs checks.** A resolved head gets no automatic required-check run. A human push, or a manual re-run, is the intended path. No new credential is added to avoid this.
- **Alternatives not taken.** A GitHub App installation token would keep attribution and workflow triggering. The owner chose to retire `BOT_PAT` and accept the loss. The owner did not ask for the App token to be evaluated, so this ADR does not.
- **Permission added.** `ai-metrics-analysis.yml` gains `pull-requests: read` so `gh-metrics` can read pull request data with `github.token`.
- **Scrub lists.** `BOT_PAT` stays in the secret-name lists of four modules under `scripts/`. Find them with `git grep BOT_PAT -- scripts`. Those lists remove a name from child environments and are kept on purpose.
- **Decision 11 item 4.** Open on 2026-11-06, done 2026-11-07 (see item 4). On 2026-11-06 the repository-level `SMOKE_ANTHROPIC_API_KEY` and `FACTORY_API_KEY` still existed, and only the owner could delete them.
- **Rollback.** Revert the #4607 pull request, then re-create the `BOT_PAT` secret. Both steps are needed because the secret was never in the repository or any environment on 2026-11-05.

## Amendment 2026-11-26: retitle and reading notes

Change: the title drops "(Except the Plugin CLI Smoke)", which the 2026-11-05 amendment had superseded. No decision changed. Read it with these facts:

- **Notes.** Dated notes now sit at each spot the 2026-11-05 amendment superseded or withdrew: Decision 5, Decision 11 item 8, the Decision 13 lead, Decision 13 item 5, two Consequences lines, and the Decision 13 Reversibility row. Decision 13 items 3 and 6 also carry notes. That amendment left them unchanged, but the residual in item 3 and the approval wait in item 6 assume a blocking check. Each note points back to that amendment.
- **Evidence.** On 2026-11-26 the advisory list holds seven entries, including `plugin-cli-smoke.yml`, and the readiness check loads all seven. The `main` ruleset requires 9 contexts on 2026-11-26, and `CLI Smoke Result` is not one (`get_branch_protection.py`). The claims ledger is [ADR-114-claims-ledger.md](../critique/ADR-114-claims-ledger.md), and the review is [ADR-114-debate-log-3.md](../critique/ADR-114-debate-log-3.md).
- **Rollback.** Revert this pull request. The title and notes return, and no behavior changes.

## Related Decisions

- ADR-101: Enforcement Planes. Required contexts match by name. Line 269 rejects environment reviewers as a fix, and this ADR overrides that for spend control.
- ADR-059: the completion gate dispatcher that byte-compares the config and dispatched files against the trusted ref.
- ADR-113: governed exceptions with rationale, owner, and expiry. The deferred registry merge would align this list with it.
- ADR-057: Prompt Behavioral Evaluation. Amended to mark the `/spec` leg non-blocking and approval-gated.
- ADR-071: Plugin hook runtime contract. Its 2026-10-08 amendment moves the real-CLI smoke to `plugin-cli-smoke.yml`.
- ADR-083 and ADR-094: amended 2026-10-08 for the deleted nightly workflow and the Copilot pin that moved out of `ai-review`.

## References

- Issue #4902: non-required failure dispositions.
- Pull request #6131: the change that implements this ADR with one `agent-approval` environment.
- The follow-up pull request that moves each job to its provider environment and splits the smoke matrix.
- Pull request #6130: the live pull request used to confirm the `resourcePath` field.
- Issue #6069 and REQ-047: retire Copilot from `ai-review` and gate pull requests on the plugin CLI smoke.
