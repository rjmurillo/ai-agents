# ADR Debate Log: name the amendment source and the split parser module in ADR-131

## Summary

- **Rounds**: 1 of 10
- **Outcome**: Consensus
- **Final Status**: unchanged (accepted)
- **Scope**: the frontmatter `date`, the last sentences of the Status section (line 16), and the References list (line 355) of `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md`.
- **Panel**: reduced panel, architect and critic. The edit changes no decision and no rule another gate reads.
- **Prior debate log**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-debate-log-3.md` (closed).
- **Claims ledger**: `.project-toolkit/critique/ADR-131-copilot-budget-gate-2026-12-14-claims-ledger.md`, rows 10, 37, and 38, and gate rows 1 and 4.

The edit does three things. It changes the frontmatter `date` from 2026-12-14 to 2026-12-15. It adds to the Status section the source that the orchestrator of the work gave for the amendment. It adds `scripts/skill_description_budget_host_config.py` to the References list.

## Evidence

Commit `98541dc9b5` (2026-12-15) moved the `host_budgets` parser out of `scripts/skill_description_budget_host.py` into the new file `scripts/skill_description_budget_host_config.py`. The gate stays in `scripts/skill_description_budget_host.py`. A `/review` taste lint reported the first file at 336 lines, above the 300 line warning mark; the split removes that warning.

At `98541dc9b5` (2026-12-15):

- `scripts/skill_description_budget_host_config.py` holds `GATE_STATES` (line 27), `HostBudget` (line 33), `_parse_gate_roots` (line 53), and `parse_host_budgets` (line 98).
- `scripts/skill_description_budget_host.py` holds `HostGate` and its `passed` property (lines 73 and 102).
- `scripts/skill_description_budget_config.py` holds `_require_ratchets_under_gates` (line 73).

The amendment source is a quote in a message from the orchestrator of the work, dated 2026-12-15: "Amend ADR-131 in place with a dated amendment if a ruling changes". The author did not read the goal brief that the quote comes from. Ledger row 38 labels the claim UNAVAILABLE from the repository.

## Round 1 Summary

### Key Issues Addressed

- Whether each ADR sentence about a file still names the file that holds the code. The architect read the amendment section and searched the ADR: each one does. The amendment items name `HostGate.passed` and `_require_ratchets_under_gates`, and neither moved.
- Whether the Status addition states more than its evidence. Both seats found one sentence that did: "It authorizes an amendment" stated the claim of the orchestrator as a fact. The sentence now starts "By that statement, the brief authorizes an amendment". The Status text claims no owner acceptance of the amendment text.
- Whether the edit changes any decision. It does not: the ADR diff holds the date, the Status sentences, and one path in the References list.
- Whether the ledger counts hold. The critic counted 38 claim rows. Rows 20, 21, and 38 are the only rows not labeled VERIFIED, so gate row 1 (35 of 38) matches. Gate row 4 adds up: 10 rows checked and 28 not run.
- Whether another reference is stale after the split. The critic searched the ADR, the ledger, the budget scripts, and the budget tests: none is.

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | Accept. No findings. One nit, the same sentence the critic reported. |
| critic | Accept. One P2: `.project-toolkit/architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md:16` stated "It authorizes an amendment" as a fact. Fixed in the same commit. |

## Final Disposition

Consensus: accept the edit. ADR status stays accepted.
