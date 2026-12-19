# ADR-131 post-merge note reduced-panel debate log, 2026-12-18

## Summary

- Record reviewed in place, [ADR-131](../architecture/ADR-131-skill-catalog-listing-budgets-and-dispositions.md), Amendment 2026-12-17.
- Claims ledger. [ADR-131 and ADR-049 post-merge claims ledger](ADR-131-post-merge-2026-12-18-claims-ledger.md).
- Outcome. Reduced-panel consensus (`architect` + `critic` per the `AGENTS.md` rule for factual number and citation amendments), 2 of 2 Accept with changes in one round, changes applied.
- Final status. Accepted. No decision changed.

## Factual amendment check

The retirement branch merged main at `2d3436367e` on 2026-12-18. That merge brings #8228, which changes the `ship` scripts, and #8211, which adds the `friction` skill. Two statements in Amendment 2026-12-17 then described only the pre-merge tree: the ceilings table, and the 0-findings result of the ADR-127 skill-rewrite gate. The amendment now date-scopes the ceilings sentence and adds a dated post-merge note. The note gives the merged ceilings, the 331-character Copilot CLI margin, the two 2026-12-18 `ship` passes, and the gate state: one finding, the owner decision of ADR-127 decision 9, red until the owner writes the record.

## Round 1

- `architect`: facts only; the note leaves the owner decision open; figures match the budget file. Accept with changes (lint suppression proof and date alignment, both for ADR-064).
- `critic`: no figure is wrong. Accept with changes:
  1. The baseline receipt has no `trust.headline` block, so its score is the aggregate `overallScore`, not `recomputed_overall`. Applied.
  2. Give the candidate pass rate (0.914) beside its score (0.921), and state `served_model_verified: false` for both receipts. Applied.
  3. Say the check fails and stays red until the owner decision lands. Applied.
  4. Widen the ledger to every edited file. Applied.
  5. The inline `taste-lint` comment on ADR-064's `id:` line: verified with `taste_lints.py` (no violation), `check_adr_lifecycle.py` (pass), and `generate_adr_index.py`.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept with changes, applied | Six ceilings match `scripts/skill_description_budget.json`; lifecycle and index checks pass. |
| critic | Accept with changes, applied | Aggregates give 0.8817 (baseline) and 0.9211 score, 0.9140 pass rate (candidate); gate prints "FAIL ship" with 1 finding. |

## Owner decision D24, 2026-12-18

The owner recorded decision D24 in commit `789fd19bbc`, and the branch merged it at `b15c78840c`. The post-merge note said "The check stays red until the repository owner writes that decision record." That sentence now records D24 and the 0-findings result. Ledger rows: section "Owner decision D24, 2026-12-18" of the claims ledger.

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | D24 `tree_key` and `aggregate_sha256` match the candidate receipt; the check prints 0 findings at `b15c78840c`; no decision changes. |
| critic | Accept | Same hashes; the reason quote is word for word; no em or en dashes. Nit, applied: name the receipt field `skill_tree_sha256`. |
