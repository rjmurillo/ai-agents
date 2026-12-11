# ADR-131 pr family fold row review, 2026-12-10

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Needs revision, concluded with the findings applied by the author and no second review round
- **Final Status**: Revised
- **Scope**: The Decision 5 row for the `pr` fold and the savings sentence in `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`. Evidence: `evals/reports/pr-family-fold-routing-2026-12-10.md`.
- **Panel**: Reduced, architect and critic, both on `sonnet`. The row edit adds no executable enforcement. Each reviewer received the diff and the report, not the author's reasoning.

## Round 1

| Agent | Verdict | Findings |
|---|---|---|
| Architect | Needs revision | The row read as if the fold were admitted. The savings sentence read as a banked saving and left the 1,837 and 2,146 figures ambiguous. The sentence reversed the Decision 5 Detail 2 keep of `pr-babysit` without saying so. |
| Critic | Needs revision | The binding-limit claim ("200 characters cannot carry six procedures") was stated as fact. The pooled counts carried no SHA or date. The second debt (stale `pr-comment-responder` handoff in `pr-test-analyzer`) had no owner or trigger. The 55 floor for the five other predecessors is derived, not registered. |

## Fixes applied

| Finding | Fix |
|---|---|
| Row read as admitted | Row states the fold failed its RoutingEval (held-out 61 of 72 and 55 of 72 against a floor of 66) and is not admitted. |
| Binding-limit claim | Row ties the claim to the held-out result and names the earlier failed attempt (`bb14296b1`). |
| Unanchored counts | Counts carry the report path, 2026-12-10, and the commit SHA where the count describes the tree. |
| Second debt without owner | Owner and trigger added. The agent is eval-gated and is not edited. |
| Savings sentence | Sentence says the 1,446 char saving is unadmitted, includes the 18 char `review` trim, and leaves the 1,837 and 2,146 figures standing. |
| `pr-babysit` keep reversed silently | Sentence names the departure from Decision 5 Detail 2. |
| Derived floor | Row says "derived floor". |

## Round 2

Not run. The author applied each finding above and re-read the row against the report. No reviewer confirmed the fixes. The decision is the owner's, per the row's own owner options.

Optional finding not applied: the 2026-12-08 amendment heading holds the 2026-12-10 sentence. Moving it is a style choice (architect P3). The diff stays on the row.

## Citation fix

The Citation Freshness gate flagged the row's `pr-test-analyzer.md:111` citation: the row's anchors name four predecessors that sit on different lines of that file. The author replaced the line citation with a section citation (Failure modes and handoff, and the Recommended next line). The decision of the row is unchanged. Outcome: concluded, no reviewer round needed for a citation form change.
