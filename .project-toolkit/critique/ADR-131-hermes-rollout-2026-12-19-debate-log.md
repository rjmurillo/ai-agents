# ADR-131 Hermes rollout reference review, 2026-12-19

## Summary

- Previous ADR-131 debate. [December 18 `push-pr` retirement review](ADR-131-post-merge-2026-12-18-debate-log.md). PR #8245's pre-Bugbot review is bound by marker `1389389507`.
- Claims. [ADR-131 claims ledger](ADR-131-claims-ledger.md). The analyst verified the archived sources and the current ADR-115 rollout policy.
- Scope. Prose and citations in [ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md). The amendment points to ADR-115 for the current Hermes rollout.

## Round 1

### Key issue

Bugbot identified that PR #8245 had replaced the historical Decision 6 account. The revision restores it, pins its historical sources, and links the rollout policy in a dated amendment and Status note.

### Reviewer votes

| Seat | Vote | Evidence |
| --- | --- | --- |
| Architect | Accept | The historical account and the December 4 keep decision are present. The four archived links resolve, and the current rollout link is in the dated amendment. |
| Critic | Accept | The accepted status and historical decision are preserved. The amended wording distinguishes the archived proposal from the current rollout. |

## Outcome

Both seats accepted. The amendment clarifies the rollout reference. ADR-131 remains accepted.

PR spec-compliance also flagged two present-tense summaries outside Decision 6. Both now point to the dated rollout reference. The component summary dates the keep decision to December 4.
