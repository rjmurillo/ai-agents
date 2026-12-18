# Stage: record

Goal: write the cycle to the ledger, so any host can resume the loop.

1. Build the cycle record: the cycle number, the start time, the issues worked,
   the PR links, the outcome (`pr`, `no-pr`, or `aborted`), and the
   scoreboard. Add `shipped` when this cycle merged a fix: one object per fix with
   `issue`, `friction_key`, `pr`, and `pre_count`. Add `live_checked` when this
   cycle measured earlier fixes: one object per fix with `friction_key`, `pr`,
   `post_count`, and `moved`.
2. Run `uv run python scripts/factory/improvement_loop.py ledger --append <record.json>`.
3. A cycle with no ready finding and no live-check result is a no-op. It appends
   no ledger record, posts nothing to any thread, and reports nothing. A cycle
   that only measured shipped fixes appends a `no-pr` record with an empty
   `worked` list and its `live_checked` list. The abort streak skips such a record.
4. When the ledger reports the abort streak reached, state that plainly in the
   T3 thread and stop the schedule.
