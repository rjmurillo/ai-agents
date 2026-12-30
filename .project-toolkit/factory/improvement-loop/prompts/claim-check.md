# Claim check

A run can pause, lose its claim, and resume after a successor claimed the same cycle.
Run this check right before each write that outlives the run: filing a prerequisite,
linking a blocked-by dependency, posting an attempted comment, and running
`mark-attempted`. The loop has no command that checks ownership. Use the `ledger` read.

1. Run `uv run python scripts/factory/improvement_loop.py ledger`. It is the same read
   that intake uses.
2. Confirm all three:
   - `claim_active` is true.
   - `claimed_at` is the same instant as the `started_at` that this run's `claim`
     printed. The first active claim owns the cycle, so a successor's claim shows its
     own time here.
   - `last_cycle` equals the `last_cycle` of the fresh `ledger` read that intake took
     right after the claim. A run that took over an active claim uses its first `ledger`
     read. A higher value means a record landed for this cycle.
3. When any of the three fails, stop. Write nothing: do not file, link, comment, or mark.
   End the run with no record, because the successor owns the cycle.
4. When the `ledger` command exits non-zero, run it once more. When it still fails, treat
   ownership as unknown: stop and write nothing, as in step 3.
