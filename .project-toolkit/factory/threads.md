# Factory threads and standing rulings

This file lists the live factory threads in `rjmurillo/ai-agents` and where each
one's canonical instructions live. It also records the standing rulings that the
factory threads follow. Before this file, those rulings lived only in thread
history.

Prime directive (Richard, 2026-12-18): everything in the factory is code.
Everything is checked in, versioned, monitored, and measured. If it is not
checked in, it does not run.

All threads run in the `richard-work` environment
(`fd1091de-31c6-4c0c-a9ad-aae3ac750b40`), project `ai-agents`
(`7060a95c-73e3-4abb-864a-2a55212cf633`).

## Live threads

| Thread | Thread id | Canonical instructions | Runs as |
|---|---|---|---|
| Friction judge | `mcp:9cf6f4d3-e86d-473f-b690-a85171d44b96` | [`.project-toolkit/operations/friction-judge/`](../operations/friction-judge/README.md) | T3 scheduled task "Friction judge cycle" (`scheduled-task:cd54e938-f136-4b01-abc7-b45eaba0b8e6`), every 6 hours, fresh session per run. That task posts to thread `thread:project:7060a95c-73e3-4abb-864a-2a55212cf633:31d3cda4-8fd5-4e77-a4e3-b1b2b8ab8c06`. The weekly queue-health task (`scheduled-task:4ce8c29e-5ff5-4e9f-bb98-f9e5efcac1bd`, Fridays 09:00) posts to `mcp:9cf6f4d3-...`. |
| Self-improvement loop | `mcp:c21f22db-ab12-426b-ba62-a1cf2ed57493` | [`.project-toolkit/factory/improvement-loop/`](improvement-loop/blueprint.yaml) | T3 scheduled task "Factory improvement loop cycle" (`scheduled-task:e6fecd69-627f-4dcd-bdeb-34fb9f1f4b33`), every 4 hours, bound to this thread. |
| v0.7.0 gap closure orchestrator | `mcp:launch:31a6718b1db29e5158d0dca4179323eb13464b7b698b6a37930694a2bb0d4f68` | Not checked in. Its charter is its launch brief in thread history ("v0.7.0 gap closure orchestrator: LLM Council plan W1-W9"). | Interactive thread. |
| Factory supervisor | `32f5b05a-be22-411f-9141-948fd471065e` | Not checked in. It owns unsettled design and policy questions under the [protocol](protocol.md#lights-out-escalation). | Interactive thread. |
| Factory judge | `mcp:launch:929ea1c3b7dbc8899a91f50fe608796e1896735c552c8a28a24aa24ae7feb570` | [Judge charter](judge.md) | `claudeAgent / claude-opus-5-6 / effort high`. Each request starts a fresh session in this thread. |
| Factory director | Task thread made by its first run | [Director charter](director.md) | T3 scheduled task every 30 minutes. June verifies observation and the live trial before handing over dispatch. The [dispatcher](dispatcher/dispatcher.md) remains the shared dispatch definition. |

Thread ids and task ids above were read from T3 on 2026-12-19, and those of the
supervisor and the judge on 2027-01-01.

The friction judge's scheduled task prompt also supplies the priority
thresholds that map measured cost to `priority:P0` through `priority:P3`.
They are stored in the `Friction judge cycle` task prompt as of 2026-12-19.

## Standing rulings

Each ruling binds every factory thread and every worker those threads start.
Read the [factory protocol](protocol.md) for settlement, escalation,
hard-block proof, and quota outage handling. A new ruling that replaces one
below follows [factory instruction changes](instruction-changes.md): use
`skillopt` for the change, and `skill-bootstrap` when the kind of change is new.

### Queue governor (Richard, 2026-12-18)

- Every issue gets a milestone at intake.
- An issue goes to v0.7.0 only when evidence ties it to a release deliverable
  or workstream, a defect in a feature the release adds or changes, a CI,
  eval, packaging or publish gate for the release, or a release plan or ADR.
  Otherwise it goes to Future.
- The friction judge owns the queue at zero unmilestoned issues.
- The judge posts a weekly queue-health line.

### Queue burn order (Richard, 2026-12-18)

- Work milestones in order: v0.7.0, then Future.
- Inside a milestone, work `priority:P0`, then `P1`, `P2`, `P3`, then
  unlabeled. Inside a tier, oldest issue first.
- Priority is the only sort key. Cost aligns to priority: the friction judge
  sets the priority labels on friction issues from measured cost, so nobody
  re-ranks a tier by cost.

### Worker model routing (Richard, 2026-12-25)

- The default worker pick is `claudeAgent / claude-opus-5-6 / effort high`.
- Harder tasks take `claudeAgent / claude-opus-5-6 / effort high`, with the
  `sol-loop` skill as the working loop.
- When the Anthropic route fails for a worker, short of a full quota outage, that
  worker switches to `codex / gpt-6.2-sol / reasoningEffort high`. A provider
  failure is a route switch, never a park.
- On 2027-01-01 he started a test of effort `medium` for default workers. Before you launch
  one, get its effort from the [worker effort test](router/WORKER-EFFORT-TEST.md#launch-a-worker).
- The dispatcher's [worker model routing](dispatcher/dispatcher.md#worker-model-routing)
  defines a harder task, the fallback, and the nudge rule.
- History: on 2026-12-19 Richard switched the default worker to
  `codex / gpt-6.2-sol / reasoningEffort high` as a quota stand-in. On
  2026-12-23 he made `claudeAgent / claude-opus-5-6 / effort high` the default.
  Early on 2026-12-25 he moved the default back to OpenAI, and at about 10:35 CT
  that day he [reversed it](https://github.com/rjmurillo/ai-agents/issues/8500#issuecomment-8071281487).
  The reversal is the ruling in force.

### Lights-out escalation (Richard, 2026-12-17)

- Apply the [lights-out escalation test](protocol.md#lights-out-escalation)
  and route qualifying reports through June.
- Never surface attestation asks, keyring unlocks, or reversible config
  decisions. Decide reversible choices in the thread and record them.
- Apply `blocked:human` only under the [label rule](protocol.md#the-blockedhuman-label)
  (Richard, 2026-12-23). A check disposition never qualifies.

### Factory judge (Richard, 2027-01-01)

- Richard ruled: "let's reduce reliance on June." The role that rules on finished
  work is part of the software factory.
- The [factory judge](judge.md) rules first on merge approvals, review `WARN`s, and
  grade disputes. June is the fallback, and rules on changes to the judge.
- The factory supervisor owns open design and policy questions, and never rules on
  finished work. It wrote the briefs.

### Native dependency facilities (Richard, 2026-12-17)

- Blockers and prerequisites use GitHub's native facilities: issue
  dependencies (blocked-by), sub-issues, and labels.
- Never express a blocker or prerequisite in prose only or in a marker comment.

## Violation ledger

[`violations.yaml`](violations.yaml) records the factory's repeated failures:
each broken rule, every dated occurrence with its evidence, the structural
fix, and the tests that enforce it. June ordered it on 2026-12-20.

- A fix that lives only in prose does not close a violation. Every
  `enforcement` path is a pytest module under `tests/` that pytest collects.
  The ledger's own tests do not count. Each module defines a test that runs,
  and it names the violation ID in code, not in a comment or a docstring. An
  entry closes only when it lists at least one module. `closed_by`
  names the merged PR of this repository, and `closure_evidence` names the
  passing run on its head. A hook, workflow, or script counts through the
  test that covers it. Entries are never deleted.
- `uv run python -m scripts.factory.violations_ledger` checks the ledger, and
  `tests/factory/test_violations_ledger.py` runs that check in CI.
- A factory thread that sees a recorded violation happen again appends the
  occurrence by PR, removes `closed_by` and `closure_evidence`, and sets the
  entry back to `open`.
