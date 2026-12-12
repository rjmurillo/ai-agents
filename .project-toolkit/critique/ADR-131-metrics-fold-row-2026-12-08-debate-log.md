# ADR Debate Log: ADR-131 Amendment 2026-12-08, `metrics` row

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P1 fixes
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, the `metrics` row of the Amendment 2026-12-08 table: Admitting RoutingEval and Status. No other text changes.
- **Panel**: reduced, architect and critic. The edit records an eval result in one row and changes no rule, no executable enforcement, and no rule another gate reads.
- **Prior debate logs**: `.project-toolkit/critique/ADR-131-copilot-listing-folds-2026-12-08-debate-log.md` and earlier ADR-131 logs, all closed.

## Evidence

- PR #8076 folds `metrics` into `observability`.
- `evals/reports/metrics-fold-routing-2026-12-08.md` at the shipped 194-char description: tuned queries 12 of 12 before and 12 of 12 after; 6 held-out queries pooled 16 of 24 before and 14 of 24 after. Held-out set 1 alone is 8 of 12 before and 6 of 12 after. The registered margin is 1 query run in 12 (Amendment 2026-12-05, registered for this row by Amendment 2026-12-08 D3).
- `scripts/skill_description_budget.py` on the PR head (2026-12-08): `src/copilot-cli/skills` 24,199 to 23,923 ListingChars, a saving of 276. The PR body carries the measured saving; the row keeps the estimate.

## Round 1 Summary

### Key Issues Addressed

- P1: the critic read the debt as having no owner decision. Amendment 2026-12-08 item 2 (D2) says each fold PR records the Copilot CLI arm and the split as debt when no harness exists. The row now cites D2 and names owner and trigger, as Amendment 2026-12-05 did.
- P1 (architect): the first edit changed the Estimated listing saving cell, outside the owner's scope of two cells. The cell is back to `271`.
- P2 (architect): "RoutingEval passed" hid that the pass rests on the D3 margin. The Status now says "passed at the 1-in-12 margin (D3)".
- P2: "Admitted" did not show items 3 and 4 of Decision 2. The row now names the checklist evidence and the notice line.

### Agent Positions

- **Critic**: numbers matched the committed first-run rows; the pass followed the registered rule. Accept after the P1 fix. The numbers changed after this seat ran (see below).
- **Architect**: debt line, Decision 3 order, and routing metadata fit the ADR; `conditional-adjunct` with `user-facing: true` passes `check_skill_routing_roles.py`. Accept after the two fixes above.

### After the seats ran

A later review found the first description dropped the `what to log` trigger (probe 8 of 8 before, 0 of 8 after). The description took the trigger back, the eval ran again, and a second held-out set was added. The row now carries the second-run result. No seat re-reviewed the new numbers.

### adr-generator exit gates

- Claims ledger: NOT RUN. The row cites one report; the critic seat checked its numbers against the rows.
- Documentation accuracy (`doc-accuracy`): NOT RUN.
- Self-consistency: the architect seat found no contradiction with other ADR text.
- Refuting seat (`analyst`): NOT RUN.

### Open P2 items, not changed

- Consequences "Negative" names the `world-model-diagnostic` debt only. The owner scoped this PR to the one row, so the `metrics` debt sits in the row.
