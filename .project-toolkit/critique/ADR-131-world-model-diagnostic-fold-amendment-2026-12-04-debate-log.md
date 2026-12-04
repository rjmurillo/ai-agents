# ADR Debate Log: ADR-131 amendment 2026-12-04, world-model-diagnostic fold

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P1 fixes
- **Final Status**: unchanged (proposed)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. Two CutList rows (`world-model-diagnostic`, `pr-autofix`), the niche-skill count, Decision 5 details 2 and 3, a dated amendment section, the Context count of CutList entries, and the frontmatter `date`.
- **Panel**: reduced, architect and critic. The edit changes no executable enforcement and no rule another gate reads.
- **Prior debate logs**: `.project-toolkit/critique/ADR-131-debate-log.md` and two 2026-12-03 re-anchor logs, all closed.

## Evidence

- PR #8012 folds `world-model-diagnostic` into `work-operating-model`.
- `evals/reports/world-model-diagnostic-fold-routing-2026-12-04.md`: 3 of 3 diagnostic queries reach `work-operating-model` in the after arm against 3 of 3 to the child in the before arm, 2 models, 2 caps. A first run with the description unchanged scored 1 of 3, 0 of 3, 1 of 3, 1 of 3.
- `a17f747a87` (#7963, 2026-12-01) folded `pr-autofix` into `pr-babysit`. #7961 (`a7964b680`, 2026-12-03) merged ADR-131.

## Round 1 Summary

### Key Issues Addressed

- Decision 5 detail 2 said the many-PR skill is `pr-babysit` while row 157 merges `pr-babysit` into `pr`. The clause now carries "until the `pr` fold decides otherwise".
- The new row read as an admitted Disposition. It now lists the two report parts that did not run (Copilot CLI arm, shown-versus-name-only split) and states "Not admitted until the PR merges with those two gaps stated".
- The amendment claimed a full list of later folds and omitted #7966. It now says "including" and names #7966.
- Context stated a fixed count of CutList entries. It now points to the amendment.
- The amendment gave the first-run order and the scope of the sample size, and states that the fold PR adds the notice lines.

### Post-review changes (same invocation, 2026-12-04)

A later `/review` pass (14 axes) raised held-out-query bias, missing first-run rows, a rollback note, and the circular "admitted at merge" wording. The ADR row and amendment now carry the held-out result, the first-run rows are committed, and the rollback path is stated. These edits changed no decision and no status.

### Agent Positions

- **Architect**: accept with P1 fixes (contradiction in detail 2, missing REQ-5 and REQ-7 disclosure, "after that date" wording).
- **Critic**: accept with P1 fixes (omitted #7966, conflicting totals, ambiguous admission state).

### Open P2 items, not changed

- The reason for reversing the keep decision is the owner's and is not readable from the repository.
- `pr-babysit` size facts in Decision 7 carry the 2026-12-01 anchor and stay dated.
- The report counts 105 and 104 skills in `arms.json` against 122 or 123 listed entries. The gap is not explained.
