# ADR-131 Amendment 2026-12-28 review: retire `windows-image-updater`

## Summary

- Previous ADR-131 debate. [December 19 Hermes rollout review](ADR-131-hermes-rollout-2026-12-19-debate-log.md).
- Claims. [Claims ledger](ADR-131-amendment-2026-12-28-claims-ledger.md).
- Scope. The amendment and the current statements it changes in [ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md).
- Panel. Reduced: architect and critic. The change touches no executable enforcement and no rule that a gate reads.
- Settled before the review. The owner ordered the retire on 2026-12-28. The RoutingEval failed, and the order stands as an override. The seats reviewed the record, not the order.

## Round 1

| Seat | Vote | Evidence |
| --- | --- | --- |
| Architect | Accept, with three P1 findings to fix before the commit | Read the whole record. Frontmatter is right, dated history is intact, and ADR-115 needs no change. |
| Critic | Disagree-and-Commit | Recomputed every count in the ledger and the report from the 96 raw rows. All match. |

### Findings and resolution

| Priority | Finding | Resolution |
| --- | --- | --- |
| P1 | Both seats: the Consequences text let an owner decision that accepts a failed RoutingEval reopen the `pipeline-validator` keep. That gave a second skill the override path | Fixed. The clause is gone |
| P1 | Architect: the override did not name the decision rule at spec line 135, which it also breaks | Fixed. The override names both rules and covers this row only |
| P1 | Architect: the record did not say why the ceilings stay | Fixed. Each root is 195 under its ceiling, inside the 200 reserve of issue #7832 |
| P2 | Architect: "no margin is registered for a retire" was too broad, and the report gave the margin to the wrong source | Fixed in both files |
| P2 | Both seats: the cost left out the 2 runs that called no skill. Architect: no rollback | Fixed |
| P2 | Architect: the pack lost its recorded reason | Fixed. The delivery pack has no room for the 12 files |
| P2 | Architect: the Status note and References left out the new section and report | Fixed |
| P2 | Architect: the amendment left out the build check and orphan scan results | Fixed. The removal checklist holds both |

The critic's dissent was the first P1 finding. The fix removes it. No seat reviewed the text after the fixes.

## Outcome

Consensus: one Accept and one Disagree-and-Commit. ADR-131 remains accepted.
