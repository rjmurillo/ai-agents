# ADR Debate Log: ADR-131 memory family fold row, 2026-12-09

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus after fixes
- **Final Status**: unchanged (accepted)
- **Scope**: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`, the memory family row of the Amendment 2026-12-08 table only. The four-skill merge-into row becomes a three-skill admitted row (`memory-gate`, `memory-maintenance`, `memory-reflexion` into `memory`) and a `memory-search` keep row.
- **Panel**: reduced, architect and critic, both on sonnet. The edit changes table rows. It changes no executable enforcement and no rule another gate reads.
- **Prior debate logs**: `ADR-131-planner-fold-2026-12-09-debate-log.md` and the earlier ADR-131 logs, all closed.

## Evidence

- `evals/reports/memory-family-fold-routing-2026-12-09.md` and its rows: retargeted pool 36 of 36 after against 35 of 36 before; held-out retargeted pool 20 of 24 against 20 of 24; `memory-search` controls 12 of 12 and 8 of 8 in both arms; first run 30 of 36 after.
- `scripts/skill_description_budget.py` on `origin/main` `e38367164` (2026-12-08) and on head `a01085110` (2026-12-08): `src/copilot-cli/skills` ListingChars 22,322 to 21,339 (983 saved).
- Entry sizes on `e38367164` (2026-12-08), as 93 plus name plus description: `memory-gate` 303, `memory-maintenance` 311, `memory-reflexion` 307, `memory-search` 305.

## Round 1 Summary

### Agent Positions

| Agent | Position | Rationale |
|---|---|---|
| architect | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Recomputed every pool from the rows; all match. State both margins, name the held-out miss, separate the four-skill estimate from this row's estimate, scope the pool to retargeted queries, and cite a source for the agent gate. |
| critic | Accept with fixes (verdict: ACCEPT_WITH_FIXES) | Every count, ceiling, SHA, and date matches. The `memory-search` saving is 60, not 0. The 983 net is for the family, not the three removed entries. The control regression names a pool, not one query. The keep rationale needs the gate's file and the exact item 6 scope. |

### Fixes applied

- The pool cells say "retargeted". The row states the 1-in-12 margin as 3 runs on 36 and 2 runs on 24, names `held:gate-1` as every held-out miss, and calls the own `memory` queries uninformative.
- The saving cell gives 922 as this row's estimate (1,227 less the 305-char `memory-search` entry) and splits the measured 983: 921 from the three removed entries, 2 from the `memory` description, 60 from the `memory-search` description.
- The `memory-search` keep row shows a saving of 60, counted in the row above.
- The control regression names the neighbor-control pool (18 of 20 to 17 of 20) and the one added miss, `research:verbatim` (2 of 4 to 1 of 4).
- The keep rationale cites `check_skill_rewrite_evidence.py` (ADR-127 decision 9) and the case trees under `evals/agents/`, and quotes item 6 scope: no live evaluations before A3 without separate owner authorization and independent safety approval. It states that the fold brief is not stored in the repository.
- The report `evals/reports/memory-family-fold-routing-2026-12-09.md` names the `chestertons-fence` metadata change in the arm diff, found while checking this row.

### Open items, not changed

- Architect asked whether the 983 net is isolated from the `origin/main` merge in the branch. No change: both ends of the measurement include that merge (`e38367164` is the merged main), and critic confirmed only the memory family changed between them.
- Critic noted "Admitted 2026-12-09" is later than the 2026-12-08 commit dates. No change: the planner row uses the same admission date and the report carries it.
