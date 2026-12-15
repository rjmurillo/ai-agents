# ADR Debate Log: re-anchor two ADR-131 citations after the host budget gate edits

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (accepted)
- **Scope**: two line-number citations in lines 57 and 64 of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no decision and no rule another gate reads.
- **Prior debate log**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-debate-log-2.md` (closed).
- **Claims ledger**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-claims-ledger.md`, row 17 and gate rows 2 and 3.

The edit changes `scripts/skill_description_budget.py:92` to `:93` (line 57), and `scripts/skill_description_budget.py:282` to `:284` (line 64).

## Evidence

Two edits on this branch moved the cited statements. Commit `d1fb9caadd` (2026-12-14) added the `BudgetReport.undescribed` field: one line above `--tighten` only, which moved from `:282` to `:283`. Commit `a2d1409e05` (2026-12-14) moved the `_REPO_ROOT` assignment below the repository imports: one line above both statements, which moved to `:93` and `:284`. A `/review` round 2 analyst seat reported the `--tighten` citation as one line off before the second edit.

At `a2d1409e05` (2026-12-14):

- `scripts/skill_description_budget.py:93` is `COPILOT_ENTRY_MARKUP_CHARS = 93`.
- `scripts/skill_description_budget.py:284` is `"--tighten",`.

## Round 1 Summary

### Key Issues Addressed

- Whether each new line holds the code its sentence describes. Both seats read lines 93 and 284: they do.
- Whether the edit changes any decision. It does not: the ADR diff holds the two numbers and no other change.
- Whether another citation to `scripts/skill_description_budget*.py` is stale. Both seats searched the ADR, and the critic searched the ledger: lines 57 and 64 and ledger row 17 are the only ones.
- The same commit relabels ledger gate rows 2 and 3 from VERIFIED to SELF-REPORTED. A `/review` round 2 agent-safety seat found that one agent pass and the author's own comparison are not independent checks. The critic read the new labels: each states only what its row supports. Rows 1 and 4 are labeled within their evidence.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept. No findings. |
| critic | Accept. One P2: ledger row 17 named a commit that did not exist yet. The row now cites `a2d1409e05` (2026-12-14). A later edit above line 93 makes both citations stale again; no gate rewrites them. |

## Final Disposition

Consensus: accept the re-anchor. ADR status stays accepted.
