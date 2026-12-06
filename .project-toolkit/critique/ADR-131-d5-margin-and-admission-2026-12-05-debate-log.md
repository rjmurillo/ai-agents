# ADR Debate Log: ADR-131 owner decision D5, margin and admission, 2026-12-05

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after P1 fixes
- **Final Status**: unchanged (proposed)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. Decision 2 item 2 (registered margin), the `world-model-diagnostic` CutList row (Admitted), the amendment preamble, and the frontmatter `date`.
- **Panel**: reduced, architect and critic. The edit changes no executable enforcement and no rule another gate reads. The owner set the margin and the admission.
- **Prior debate logs**: `ADR-131-world-model-diagnostic-fold-amendment-2026-12-04-debate-log.md` and the earlier ADR-131 logs, all closed.

## Evidence

- Owner decision D5 of 2026-12-05, relayed in the PR #8012 work brief: register a 1-in-12 (about 10%) RoutingEval margin, admit the `world-model-diagnostic` row, and record the Copilot CLI arm and the shown-versus-name-only split as debt.
- `evals/reports/world-model-diagnostic-fold-routing-2026-12-04.md`: held-out 11 of 12 against a 12 of 12 baseline, which is 1 run below baseline.

## Round 1 Summary

### Key Issues Addressed

- One run in twelve is 8.3 percent, not 10. The ADR keeps the owner's words and states that the count is the rule.
- The owner set no payment trigger for the Copilot CLI and split debt. The ADR says so and invents none.

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Add a carve-out to the Decision 2 MUST for owner-recorded debt, scope the margin, state the debt owner and trigger, date the amendment heading |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Drop the rate reading, state the margin was registered after the result, name the pooled scope, record the debt owner and trigger |

### Fixes applied

- Decision 2 item 2 gains a carve-out for owner-recorded debt, and the margin is fold-scoped, count-based, pooled across models and caps, and dated after the result.
- A new `## Amendment 2026-12-05` section holds the D5 text, with owner and trigger for the debt. The Consequences list names the debt.
- The report states the margin as registered after the result, and no longer says the owner accepted the result.

- Final `/review` pass: the two amendment sections now read oldest first, and the row and report say the result is on the limit.

### Open items, not changed

- The name D5 clashes with Decision 5 of the ADR. The ADR text says "owner decision D5" and "Decision 5" for the CutList. A rename is out of scope.
