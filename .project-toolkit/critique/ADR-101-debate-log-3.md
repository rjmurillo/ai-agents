# ADR-101 debate log for factory verification

## Summary

- **Rounds** 2 of 10
- **Prior debate log** [ADR-101 debate log 2](ADR-101-debate-log-2.md)
- **Outcome** Consensus
- **Final status** Accepted

The amendment records the factory integration decision. The operator authorized
delivery of the policy and retained post-cutover measurement on [#8329](https://github.com/rjmurillo/ai-agents/issues/8329).
The native dependency on [#8326](https://github.com/rjmurillo/ai-agents/issues/8326)
covers the cutover. The claim refutation seat checked the [claims ledger](ADR-101-claims-ledger.md)
against the working tree and the issue. It identified a moved reference and
clarified when a ratio is available. Both findings were resolved before review.

## Round 1

| Agent | Position | Findings |
|---|---|---|
| Architect | Block | Cutover could lose train state or promotions, the standalone model lacked a binding, and the promotion rule lacked incident intake. |
| Critic | Block | The pre-cutover local runner could apply the train instructions early, and a terminal grant could strand the active slot. |

Both reviewers also found that a concurrent external merge could move the
target between the head-bound merge check and the actual merge.

## Round 2

| Agent | Position | Findings |
|---|---|---|
| Architect | Accept | The changes resolve the migration, routing, incident and target verification findings. |
| Critic | Accept | Cutover, retry and merge-parent checks resolve the blocking findings. An older ledger may omit the new incident field. Its incident-history check already covers the migration. |

The train begins after validated director cutover. The local job keeps its
existing routing and merge authority until then. Cutover imports pending
launches and reconciles saved actions. Recovery stays within the same slot
and checks T3 and GitHub before issuing a new grant. The dispatcher tracks
verified incidents by surface and excludes merges with an unexpected parent
from the verified metering cohort.

The reviewers worked in separate Codex subagent contexts on the same model.
The two positions count as one review signal under ADR-101. No required
GitHub workflow or ruleset changed. Live train behavior and savings remain
unmeasured.

## Delivery review

The correctness review identified safe handling for a rejected grant, worker
verification of the active grant, and a slot release race after an external
merge. The policy now distinguishes a rejected send from an uncertain reply,
requires the acknowledged grant for branch mutations and merge, and waits for
the prior action to drain before releasing any slot. Grant failures count in
quota outage detection. An independent rollout fixture covers the legacy
handoff, grant recovery, and worker authorization decisions.

Citation validation found a stale reference in the regrouped ADR references.
An independent reviewer checked the actual `adr-review-policy` and hook
bypass audit definitions and accepted the updated references.
