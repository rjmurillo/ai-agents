# ADR Debate Log: ADR-131 github-url-intercept fold row, 2026-12-08

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after fixes
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, the `github-url-intercept` row of the Amendment 2026-12-08 table only: Admitting RoutingEval, Estimated listing saving, and Status cells.
- **Panel**: reduced, architect and critic. The edit changes one table row. It changes no executable enforcement and no rule another gate reads.
- **Prior debate logs**: `ADR-131-copilot-listing-folds-2026-12-08-debate-log.md` and the earlier ADR-131 logs, all closed.

## Evidence

- `evals/reports/github-url-intercept-fold-routing-2026-12-08.md` and its rows: URL queries 12 of 12 after against 12 of 12 before; held-out 12 of 12 against 12 of 12; 0 error rows of 120.
- `scripts/skill_description_budget.py` before and after the fold: `src/copilot-cli/skills` ListingChars 24,199 to 23,953 (246 saved).

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Recomputed the pooled result from the rows: 0 runs below baseline. Cite the admission authority, state that the debt sits outside the Decision 4 debt, and name the fold by a number or commit, not a title. |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Every number matches the rows. Fix the contradictory after-arm source, narrow the held-out claim, cite the search behind the no-harness claim, and state the 12 of 12 ceiling and the verbatim-query bias. |

### Fixes applied

- The Status cell names the authority: the owner's 2026-12-08 fold direction, which admits the row on a passing RoutingEval. It cites fold commit `72677928e`.
- After the PR opened, the Status cell also names fold PR #8077, as architect asked. No other text changed.
- The debt clause states that it sits outside the Decision 4 debt and its trigger, as Amendment 2026-12-05 item 3 did.
- The report names one after-arm source, states how the before arm resolved symlinks, narrows the held-out claim, cites the search for a Copilot CLI harness, and lists the 12 of 12 ceiling and the verbatim-query bias.

### Open items, not changed

- Critic proposed a Negative-consequences bullet for this debt, as Amendment 2026-12-05 added for `world-model-diagnostic`. Not applied: the fold brief limits the ADR edit to this row. The row cell carries owner, trigger, and scope of the debt.
