# ADR-131 margin wording review, 2026-12-10

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Status**: Accepted
- **Scope**: Decision 2 item 2 and Amendment 2026-12-05 item 1
- **Panel**: Architect and critic reviewed the prose edit.
- **Related review**: [Decision D5 margin and admission](ADR-131-d5-margin-and-admission-2026-12-05-debate-log.md)

## Evidence

- The earlier review records the owner's one-run margin. One of 12 is about 8.3%.
- The architect recounted the four held-out cells across the models and caps. The baseline scored 12 of 12 and the after arm scored 11 of 12. The sole miss was in the Sonnet run at the lifted cap.
- The critic compared the ADR against the base and confirmed that the two substitutions account for the full change.

## Round 1

| Agent | Verdict | Rationale |
| --- | --- | --- |
| Architect | Accept | Decision 2 item 2 retains the binding count, pooled scope, and owner registration rule. The December 5 amendment points to that item. |
| Critic | Accept | The cross-reference preserves the December 8 extension and the diff leaves the debt trigger intact. |

## PR follow-up

Bugbot flagged the last-updated date on PR #8098. ADR-073 defines that date,
and the doc date check reproduced the warning. The follow-up updates the
frontmatter date to 2026-12-10 and regenerates the matching index entry.
