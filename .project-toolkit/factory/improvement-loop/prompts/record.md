# Stage: record

Goal: write the cycle to the ledger, so any host can resume the loop.

1. Build the cycle record: the cycle number, the start time, the issues worked,
   the PR links, the outcome (`pr`, `no-pr`, `aborted`, or `error`), and the
   scoreboard. Add `shipped` when this cycle merged a fix: one object per fix with
   `issue`, `friction_key` (empty when the finding had none), `pr`, `pre_count`,
   and `merged_at`. Add `live_checked` when this cycle measured earlier fixes: one
   object per fix with `friction_key`, `pr`, `post_count`, and `moved`.
2. Run the scoreboard here when live-check did not run this cycle (an aborted
   cycle), so every record carries one.
3. Run `uv run python scripts/factory/improvement_loop.py ledger --append <record.json>`.
4. A cycle with no ready finding and no measurable live check never claims. It is
   a no-op: it appends no ledger record, posts no claim, posts nothing to any
   thread, and reports nothing. A cycle that only measured shipped fixes appends a
   `no-pr` record with an empty `worked` list and its `live_checked` list. The
   abort streak skips such a record. A claim is superseded by the next ledger
   record, so a claimed cycle always ends in a record. Outcome `error` is for a
   cycle that ship could not finish because `check-paths` kept failing with exit 2
   or 3. It carries no PR links, and the abort streak counts it like `no-pr`.
5. When the ledger reports the abort streak reached, state that plainly in the
   T3 thread and stop the schedule.
