# Stage: record

Goal: write the cycle to the ledger, so any host can resume the loop.

1. Build the cycle record: the cycle number, the start time, the issues worked,
   the PR links, the outcome (`pr`, `no-pr`, or `aborted`), and the
   scoreboard.
2. Run `uv run python scripts/factory/improvement_loop.py ledger --append <record.json>`.
3. A cycle with no ready finding is a no-op. It appends no ledger record,
   posts nothing to any thread, and reports nothing.
4. When the ledger reports the abort streak reached, state that plainly in the
   T3 thread and stop the schedule.
