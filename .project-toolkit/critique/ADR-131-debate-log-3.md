# ADR-131 debate log for 2026-12-17

## Summary

- Record reviewed in place, [ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md).
- Prior debate log. [Copilot budget gate debate 5](ADR-131-copilot-budget-gate-2026-12-14-debate-log-5.md), after [debate log 2](ADR-131-debate-log-2.md).
- Outcome. Consensus, 6 of 6 Accept in two rounds.
- Final status. Accepted. The review covers the amendment for #7587 and #7588.

## Catalog retirement and routing

D20 Option B supersedes the keep decision for `push-pr` only. The owner retained `validate-pr-description`. The initial removal failed. D23 Option A changed the descriptions of `ship` and `github` and kept the same query set. The decision still requires PR #8151 to settle. The original descriptions and skill remain in `680237fcaa`.

## Round 1

The architect and independent thinker voted Disagree and Commit. Four roles voted Accept. The [report](../../evals/reports/push-pr-retire-routing-2026-12-17.md) now dates the margin to Round 2 and states the commit handoff, checks-only and G4 limits. Each shortened skill has one control per model at the lifted cap. Round 2 reused the held-out queries.

## Round 2

The architect, analyst, independent thinker and security reviewer checked the clarifications and voted Accept. The other votes stand. Round 2 reached the target on 24 of 24 requests and passed 16 of 16 controls per arm. The Copilot CLI arm remains unmeasured. The probes measure visibility on Claude Code only.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | The report needed to distinguish the provisional Round 1 margin from the D23 limit. |
| critic | Accept | The six ceilings match the budget file. State the limits of the G4 controls. |
| independent-thinker | Accept | The word Commit matches a request. The driver requires a clean tree. |
| security | Accept | The publication control cannot prove checks-only behavior. |
| analyst | Accept | Recounted both rounds. The candidate moved from 10 wrong routes to zero. |
| high-level-advisor | Accept | Routing takes priority over listing savings. The review date is 2027-03-01. |
