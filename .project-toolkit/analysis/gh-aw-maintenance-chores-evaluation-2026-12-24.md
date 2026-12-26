# GitHub Agentic Workflows for maintenance chores: drop

Issue #8343. Read 2026-12-24 (US Pacific) at base `47b533303c` (2026-12-24),
with gh-aw v1.4.8, the newest release not marked as a prerelease on 2026-12-24.

**Verdict: drop gh-aw for all four chore classes.** A gh-aw agent job cannot run
unattended in this repository. The gh-aw operations that need no model do not
fit the chores. Existing scripts and workflows already cover the
mechanical part of three of the four chores with no model call.

## Keep or drop, per chore class

| Chore class | Call | gh-aw here | What exists here |
|---|---|---|---|
| Activity and queue health reporting | Drop | Blocked: waits for a reviewer on each run | `python -m scripts.friction_judge queue`: counts and drift for 0 tokens, 8.78 to 9.92 s over 3 runs (2026-12-24) |
| Stale PR branch updates | Drop | 0 tokens, no schedule, and CI on each updated PR waits for approval | `update_pr_branch.py` in the `github` skill: 0 tokens, one PR at a time, can pin the head SHA |
| Label upkeep | Drop | 0 tokens, but creates only labels that agentic workflows name | `label-pr.yml` and `label-issue-source.yml`: 0 tokens, 0 failures in the newest 100 runs of each (2026-12-24) |
| Cache and memory cleanup | Drop | 0 tokens, but matches only `memory-` cache keys: 0 of 172 caches here (2026-12-24) | No cache cleanup job was found in `.github/workflows` (searched 2026-12-24) |

The last row is a gap that gh-aw does not fill.

## The blocking defect

Four facts together stop a gh-aw agent job from running unattended here:

1. The repository owner is a user account. The gh-aw path that needs no stored
   token, `copilot-requests: write`, "requires an organization-owned repository"
   ([gh-aw auth reference, v1.4.8][auth]).
2. The other paths need a stored model credential, or an identity federation setup
   with the model provider. ADR-114 Decision 1 covers both: it puts every job that
   calls a model in an `agent-*` environment.
3. All four `agent-*` environments require a reviewer (environments API,
   2026-12-24). An unattended run stops there and waits.
4. The owner deleted every job behind those environments in `f8398e1b2d`
   (2026-11-27, #7654), because the jobs only waited for approval and added noise.

A gh-aw version of the queue health chore sets the environment that ADR-114 asks
for. Compiled with v1.4.8, that setting reaches all 5 generated jobs: `activation`, `agent`, `detection`, `safe_outputs`,
and `conclusion` (2026-12-24).

The two-week trial did not run. The issue accepts a blocking defect with evidence
in its place. To run the trial, someone must reverse ADR-114 or approve each run
by hand, and a hand-approved run does not test an unattended chore. One approved
run would give a token figure. It would not change the call, because the chore
would still wait for a person each week.

## Comparison for one chore: weekly queue health

| Measure | gh-aw | T3 scheduled thread | Script alone |
|---|---|---|---|
| Tokens per run | `NOT MEASURED` here: blocked | 793,928 prompt and 4,919 output, 10 calls, one run (2026-12-18) | 0 |
| Failure modes seen | Expired token, 20-minute timeout, model unavailable, agent error (other repositories, below) | Late start | None in 3 runs (2026-12-24) |
| Where a maintainer reads the result | An issue, the Actions run page, and run artifacts | The T3 thread, on the owner's host | Standard output |
| When the substrate is down | GitHub can delay or drop a scheduled run ([GitHub Docs source][sched]). A run that starts and fails opens a failure issue by default | One late run: asked for at 17:00:03Z, started at 20:42:52Z, finished (2026-12-18). A run missed while the host is off: `NOT MEASURED` | Follows whatever runs it |
| Longest outage seen | aspire.dev: 39 runs in a row with no success, 2026-05-21 to 2026-07-10 | None in one run (2026-12-18) | None in 3 runs (2026-12-24) |

The T3 figure is one run of the dedicated weekly task "Weekly queue health line"
on `claude-opus-5-5`, not the friction judge's own cycle. It comes from the request
log. The prompt count includes cache reads. The script only counts issues and drift.
The T3 agent also does the judgment work, such as release necessity and ownership,
so the two columns do not cover the same work. No like-for-like token comparison with
gh-aw exists, because the blocker stops the gh-aw side.

The issue's token rule says drop when gh-aw costs more than the thread. That rule
is not what decides this. Nobody measured gh-aw on this chore here, and the
figures below are proxies: another repository, other prompts, other models.

### Proxy figures from the gh-aw project's own runs

Source: `gh aw logs <workflow> --repo github/gh-aw -c 10 --json`, 2026-12-24. The
newest 10 runs of each workflow. One AI credit is $0.01
([gh-aw cost reference, v1.4.8][cost]).

| Workflow (read 2026-12-24) | Succeeded | Median credits, metered successes | Median Actions minutes |
|---|---|---|---|
| `weekly-issue-summary` | 7 of 10 | 72.3 (n=7) | 15.5 |
| `daily-issues-report` | 7 of 10 | 18.7 (n=7) | 13 |
| `workflow-health-manager` | 9 of 10 | 8.5 (n=9) | 16.5 |
| `auto-triage-issues` | 10 of 10, 8 with no metered model call | 6.1 (n=2) | 3.5 |
| `issue-triage-agent` | 0 of 10 | none | 7.5 |
| `pr-triage-agent` | 0 of 10 | none | 9 |

All 10 `issue-triage-agent` failures are classed `driver_exit`, and all 10
`pr-triage-agent` failures `agent_logic` (2026-12-24). The newest
`weekly-issue-summary` failure records `model_unavailable`.

This table uses credits, not tokens. The reported `token_usage` field does not
match the raw per-request records in several runs, so it does not compare with
the T3 count.

### What the compiled chore looks like

The chore source, compiled with `gh-aw compile --no-check-update`:

```yaml
on:
  schedule: weekly on friday
  workflow_dispatch:
permissions:
  contents: read
  issues: read
  pull-requests: read
engine: copilot
environment: agent-copilot
strict: true
timeout-minutes: 10
tools:
  github:
    toolsets: [issues, pull_requests]
safe-outputs:
  create-issue:
    max: 1
```

The result is one lock file of 2,283 lines and 164,367 bytes (2026-12-24). Against
this repository's own rules:

- actionlint 1.7.12 reports 6 errors, so the pre-commit `actionlint` job fails. The
  keys it rejects can be newer than that actionlint release.
- `scripts/validate_workflows.py` passes. All `uses:` lines carry a commit SHA.
- The file opens with a generated "DO NOT EDIT" header, which `universal.md`
  MUST NOT 5 bans.
- The jobs run on `ubuntu-latest` and `ubuntu-slim`, not the ARM runners ADR-055 sets.

## The operations that need no model

gh-aw also generates `agentics-maintenance.yml`. It calls no model, and actionlint
reports 0 errors on it (2026-12-24). It still does not fit:

- The compiler does not generate it without an agentic workflow. With only an
  `aw.json` file, `compile` stops with "no workflow markdown files found".
- In the file compiled here, the daily schedule only closes expired gh-aw items.
  Branch updates, labels, and reports run only on manual dispatch or a workflow call.
- That file has no cache cleanup operation, because the chore uses no gh-aw cache
  memory. In the v1.4.8 source, the cleanup lists only caches with a `memory-` key
  and groups them by the key without its run ID.
- The branch update covers every mergeable, non-draft, same-repository PR. The
  factory merge train lets only the front PR refresh against `main`
  (`.project-toolkit/factory/dispatcher/dispatcher.md`, "Merge train").
- It pushes with `GITHUB_TOKEN`. GitHub then creates the PR's workflow runs in an
  "approval-required" state ([GitHub Docs source][token]), so each updated PR
  waits for a person.
- Its activity report covers agentic workflow runs, not the issue queue.

## The source of the idea no longer runs it

The issue cites microsoft/aspire.dev as a repository that runs gh-aw in production.
On 2026-12-24 its tree holds no agentic workflow source and no lock file. The
generated maintenance workflow is the only gh-aw workflow left.

| aspire.dev workflow (read 2026-12-24) | Runs | Succeeded | Outcome |
|---|---|---|---|
| `update-integration-data` (gh-aw) | 80 | 31 | Replaced by a script, 2026-07-21 |
| `ci-coach` (gh-aw) | 27 | 2 | Deleted, 2026-07-02 |
| `issue-arborist` (gh-aw) | 36 | 0 | Deleted, 2026-07-02 |
| `workflow-health-manager` (gh-aw) | 37 | 4 | Deleted, 2026-07-02 |
| `update-integration-data` (script) | 146 | 96 | Running |
| `agentics-maintenance` | 176 | 175, 1 in progress | Running, 0 manual dispatches |

- [PR 1351][p1351] (merged 2026-07-21) gives the reason for the replacement: "Every
  step the agent performed was already deterministic".
- The 39-run outage had more than one cause: 29 runs failed within about 2 minutes,
  5 hit the 20-minute agent cap, 2 failed at activation, and 3 were cancelled
  (jobs API, 2026-12-24). [PR 1342][p1342] (2026-07-09) blames an expired personal
  token. An earlier fix blamed the gh-aw version ([PR 1325][p1325], 2026-07-02) and
  did not end it. The 3 runs after the token fix hit the 20-minute cap.
- The script is not failure-free: 50 of 146 runs failed (2026-12-24).
- The maintenance workflow had 0 manual dispatches (2026-12-24), so nobody
  started its report or branch update operations by hand.

## Secondary line: agent setup declared in the tree

Nothing to adopt. aspire.dev declares `.mcp.json`, `.agents/skills`, and
`copilot-setup-steps.yml`. This repository already has all three at `47b533303c`
(2026-12-24).

## What would reopen this

- The owner changes ADR-114 to let a scheduled job call a model without a reviewer.
  An organization with central Copilot billing, or identity federation, then removes
  the stored token. Central billing or federation is not enough without the ADR change.
- Even then, the chore must need a model's judgment and have no script.

## Limits

- No gh-aw agent job ran in this repository.
- The T3 token figure is one run.
- The gh-aw project changes fast: v1.5.6 (2026-12-23) was already out as a prerelease.
- Whether the `agent-copilot` environment still holds a token was not checked.

## Final calls

- Activity and queue health reporting: **drop**. gh-aw waits for a reviewer on each
  run, and a script already gives the counts for 0 tokens.
- Stale PR branch updates: **drop**. 0 tokens on both sides, and CI on each updated
  PR waits for approval.
- Label upkeep: **drop**. 0 tokens on both sides, and gh-aw covers only its own labels.
- Cache and memory cleanup: **drop**. It matches 0 of 172 caches (2026-12-24).

[auth]: https://github.com/github/gh-aw/blob/v1.4.8/docs/src/content/docs/reference/auth.mdx
[cost]: https://github.com/github/gh-aw/blob/v1.4.8/docs/src/content/docs/reference/cost-management.md
[token]: https://github.com/github/docs/blob/main/data/reusables/actions/actions-do-not-trigger-workflows.md
[sched]: https://github.com/github/docs/blob/main/data/reusables/actions/schedule-delay.md
[p1351]: https://github.com/microsoft/aspire.dev/pull/1351
[p1342]: https://github.com/microsoft/aspire.dev/pull/1342
[p1325]: https://github.com/microsoft/aspire.dev/pull/1325
