# ADR-107 debate log for citation positions

## Summary

- Record reviewed on 2026-12-17, [ADR-107](../architecture/ADR-107-canonical-skill-contracts-and-harness-projections.md).
- Prior debate log. [Pilot change](ADR-107-debate-log-4.md).
- Outcome. Consensus, 6 of 6 Accept in one round.
- Final status. Accepted.

## Round 1

The reverse citation check found four stale citations after the pilot amendment in
the retirement commit "refactor(skills): retire push-pr and route PR publication to ship" (2026-12-17, #7587) moved the later text up one line. Wrapping the opening sentence at
line 308 restored the positions from `680237fcaa`. A word comparison found no
change in the decision. This keeps the line references in ADR-109, the citation
validator and its tests intact.

## Reviewer positions

| Reviewer | Vote | Evidence |
|---|---|---|
| architect | Accept | Unchanged lines match their former positions. |
| critic | Accept | Heading positions and the 754-line count match the base. |
| independent-thinker | Accept | Lines 319, 446 and 523 match their original positions. |
| security | Accept | The scope of the runtime claim stays the same. |
| analyst | Accept | Section 6 starts at line 319 again. |
| high-level-advisor | Accept | The paragraph occupies lines 308 through 317 again. |
