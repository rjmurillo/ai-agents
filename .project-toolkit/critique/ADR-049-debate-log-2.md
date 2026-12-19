# ADR-049 reduced-panel debate log for 2026-12-17

## Summary

- Record reviewed in place, [ADR-049](../architecture/ADR-049-pre-pr-validation-gates.md).
- Prior debate log. [ADR-049 debate log](ADR-049-debate-log.md) (6 of 6 Accept on 2026-12-17).
- Outcome. Reduced-panel consensus (`architect` + `critic` per `AGENTS.md` rule for factual number and citation amendments), 2 of 2 Accept in two rounds.
- Final status. Accepted. Covers the Round 3 RoutingEval and tightened Copilot CLI ceiling numbers at line 97.

## Factual amendment check

Item 3 (`ADR-049:97`) updates the cited RoutingEval round from Round 2 to Round 3 (`24` publication requests to `ship`) and updates the referenced Copilot CLI ceilings in [ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md) from `7,694` and `14,429` to `7,701` and `14,436`. The repository pre-push hook (`scripts/validation/pre_pr.py`) and the `ship` driver clean-tree preflight boundary remain unchanged, and the PR #8151 hold remains in place.

## Round 1

The `critic` voted Accept on ADR-049 line 97 directly. The `architect` confirmed ADR-049 line 97 matched ADR-131 and `scripts/skill_description_budget.json:15-16`, but voted Revise overall until line 93 of [the RoutingEval report](../../evals/reports/push-pr-retire-routing-2026-12-17.md) corrected `156` chars to `154` chars for `github` to match `ADR-131:319`.

## Round 2

After `push-pr-retire-routing-2026-12-17.md:93` was updated to `154` chars, both seats verified cross-document consistency and voted Accept.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | `ADR-049:97` matches `ADR-131:317,327`, `push-pr-retire-routing-2026-12-17.md:93,95`, and `scripts/skill_description_budget.json:15-16` (`7,701` and `14,436`), in 118 lines. |
| critic | Accept | `ADR-049:97` accurately records D20 Option B, D23 Option A, PR #8151 hold, preflight boundary, Round 3 routing, and Copilot CLI ceilings. |
