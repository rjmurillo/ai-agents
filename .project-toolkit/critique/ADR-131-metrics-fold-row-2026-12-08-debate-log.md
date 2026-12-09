# ADR Debate Log: ADR-131 Amendment 2026-12-08, `metrics` row

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P1 fix
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, the `metrics` row of the Amendment 2026-12-08 table: Admitting RoutingEval, Estimated listing saving note, and Status. No other text changes.
- **Panel**: reduced, critic only. The edit records an eval result in one row and changes no rule, no executable enforcement, and no rule another gate reads.
- **Prior debate logs**: `.project-toolkit/critique/ADR-131-copilot-listing-folds-2026-12-08-debate-log.md` and earlier ADR-131 logs, all closed.

## Evidence

- PR #8076 folds `metrics` into `observability`.
- `evals/reports/metrics-fold-routing-2026-12-08.md`: tuned queries 12 of 12 before and 12 of 12 after; held-out 7 of 12 before and 6 of 12 after. The registered margin is 1 query run in 12 (Amendment 2026-12-05, registered for this row by Amendment 2026-12-08 D3).
- `scripts/skill_description_budget.py` at `5f84fc4da` (2026-12-08): `src/copilot-cli/skills` 24,199 to 23,908 ListingChars.

## Round 1 Summary

### Key Issues Addressed

- P1: the critic read the debt as having no owner decision. Amendment 2026-12-08 item 2 (D2) says each fold PR records the Copilot CLI arm and the split as debt when no harness exists. The row now cites D2 and names owner and trigger, as Amendment 2026-12-05 did.
- P2: the 291 saving had no source. The row now names the script and commit.
- P2: "Admitted" did not show items 3 and 4 of Decision 2. The row now names the checklist evidence and the notice line.

### Agent Positions

- **Critic**: numbers match the committed JSONL rows; the pass follows the registered rule, held-out exactly on the limit. Accept after the P1 fix.

### Open P2 items, not changed

- Consequences "Negative" names the `world-model-diagnostic` debt only. The owner scoped this PR to the one row, so the `metrics` debt sits in the row.
