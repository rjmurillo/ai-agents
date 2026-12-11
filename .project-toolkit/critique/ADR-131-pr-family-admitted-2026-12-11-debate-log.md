# ADR Debate Log: ADR-131 PR-family row admitted after RoutingEval round 4

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (accepted)
- **Scope**: the `pr-comment-responder`, `pr-babysit`, `maintainer-review`, `reviewer-findings`, `takeover`, `modernize` row of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`: evidence and disposition columns.
- **Panel**: reduced panel, architect and critic. The edit records a result under Decision 2 and an owner decision. It changes no executable enforcement and no decision.

The row moves from "Approved in direction, not admitted" to "Admitted 2026-12-11". The evidence column cites `evals/reports/pr-family-fold-routing-2026-12-11-round4.md`. The disposition cites owner decision D6 (2026-12-11, "A: Approve, add record") and `evals/skill-rewrites/pr/owner-decision.json`, honored under ADR-127 Amendment 2026-12-11.

## Round 1 Summary

### Key Issues Addressed

- Whether the cited numbers match the report: main 87 of 96 after against 91 before, floor 83; held-out 72 of 72 against 72, floor 66. Both seats compared the row with the report: they match.
- The critic found the first draft dropped report caveats (main pool is training data, `pr-babysit` fell from 22 of 24 to 16 of 24, the held-out before arm also scored 72 of 72, no dev run of the frozen text), omitted `--char-budget 80000`, kept the stale "Debt if admitted" wording, did not cite the source of the 14,710 figure, and quoted D6 without a source. The row now carries each caveat, the budget, "Debt", the measuring command, and the source of the D6 quote.
- Whether the 2026-12-10 failure stays visible. The row keeps it as history with its numbers.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept with two P2 findings (caveats, char budget). Both applied. |
| critic | Needs revision (three medium, four low). All applied. |

## Final Disposition

Consensus after the revision: accept the row edit. ADR status stays accepted. The revised row was not re-reviewed by the panel; the changes only add the caveats the seats named.
