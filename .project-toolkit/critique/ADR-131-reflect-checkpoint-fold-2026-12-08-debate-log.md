# ADR Debate Log: ADR-131 row update 2026-12-08, reflect and checkpoint fold

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after fixes
- **Final Status**: unchanged (accepted record, amendment table row updated)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. One row of the `## Amendment 2026-12-08, Copilot listing folds` table: the `reflect`, `checkpoint` row, columns Admitting RoutingEval, Listing saving, and Status.
- **Panel**: reduced, architect and critic. The edit records eval evidence for one row. It changes no executable enforcement and no rule another gate reads.
- **Prior debate logs**: `ADR-131-copilot-listing-folds-2026-12-08-debate-log.md` and earlier, all closed.

## Evidence

- Report: `evals/reports/reflect-checkpoint-fold-routing-2026-12-08.md` and its folder (raw jsonl rows, `prereg.md`, first-run and tune records).
- Both reviewers recounted the 208 final rows and the 160 first-run rows from the jsonl files. Every count in the row matches.

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Control regression filed as debt outside the Decision 2 item 2 carve-out, regression understated, date basis, count anchor |
| critic | Accept with fixes (verdict: READY_WITH_FIXES) | Held-out baseline at ceiling, held-out vocabulary overlap, regression understated, pass-rule order not timestamped, "Admitted" before merge |

### Fixes applied

- The Debt list now holds only the Copilot CLI arm and the shown-versus-name-only split. The `retrospective:systemic-correction` regression is recorded as a non-gating control regression, with its first-run 4 of 4 after score.
- The held-out pool carries "(baseline at ceiling)".
- The count `24,199 to 23,655` carries the SHAs `dd00f7956` and `97d1c54c0`.
- Status reads "Admitted 2026-12-08 on merge of PR #8078".
- The report Limits section states the held-out vocabulary overlap, that the tuned pool is not independent, that the pass-rule order rests on `prereg.md` text, and that dates are local (UTC-8).
- The report Controls section states that the tune moved the control from 4 of 4 to 0 of 4.

### Open items, not changed

- The admission sits on the registered 1-in-12 limit (2026-12-08 D3) in the tuned pool. Both reviewers found no blocking defect.
