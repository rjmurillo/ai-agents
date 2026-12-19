# ADR-049 reduced-panel debate log for 2026-12-18

## Summary

- Record reviewed in place, [ADR-049](../architecture/ADR-049-pre-pr-validation-gates.md).
- Prior debate log. [ADR-049 debate log 2](ADR-049-debate-log-2.md) (2 of 2 Accept on 2026-12-17).
- Claims ledger. [ADR-131 and ADR-049 post-merge claims ledger](ADR-131-post-merge-2026-12-18-claims-ledger.md).
- Outcome. Reduced-panel consensus (`architect` + `critic` per the `AGENTS.md` rule for factual number and citation amendments), 2 of 2 Accept with changes in one round, changes applied.
- Final status. Accepted. No decision changed.

## Factual amendment check

The retirement branch merged main at `2d3436367e` on 2026-12-18. The merge adds the `friction` skill (#8211), so the measured Copilot CLI ceilings in `scripts/skill_description_budget.json` moved from 7,701 and 14,436 to 7,833 and 14,669. Item 3 (`ADR-049:97`) now gives both pairs with their dates. The frontmatter `date` moves to 2026-12-18, the last-updated date that ADR-073 defines.

## Round 1

Both seats read the uncommitted diff and the claims ledger.

- `architect`: the edits record facts only; all six ceilings match the budget file; no contradiction with ADR-131. Accept with changes: confirm the ADR-064 lint suppression takes effect, and align frontmatter dates.
- `critic`: no figure is wrong. Accept with changes: widen the ledger to every edited file, and name the date overwrite.

Applied: the ledger gained rows for the Hermes count, the ADR-064 `id:` line (taste-lints reports no violation; the lifecycle check passes), and the frontmatter dates. ADR-064 already read 2026-12-18.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept with changes, applied | `ADR-049:97` matches `scripts/skill_description_budget.json` (7,833 and 14,669) and ADR-131 Amendment 2026-12-17 post-merge note. |
| critic | Accept with changes, applied | Budget script output equals the ceilings; 15,000 minus 14,669 is 331. |
