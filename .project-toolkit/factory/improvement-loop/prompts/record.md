# Stage: record

Goal: write the cycle to the ledger, so any host can resume the loop.

1. Build the cycle record: the cycle number, the start time, the issues worked,
   the PR links, the outcome (`pr`, `no-pr`, `aborted`, or `error`), and the
   scoreboard. Add `shipped` when this cycle merged a fix: one object per fix with
   `issue`, `friction_key` (empty when the finding had none), `pr`, `pre_count`,
   and `merged_at`. Add `live_checked` when this cycle measured earlier fixes: one
   object per fix with `friction_key`, `pr`, `post_count`, and `moved`. Add `blocked`
   when this cycle linked a finding to a prerequisite with a blocked-by dependency
   (see `prompts/prerequisite.md`): the finding numbers. List a finding in `blocked`
   only when a fresh read now shows an open blocked-by on it, never in `worked`. The
   `ledger --append` call reads each listed finding and refuses the record when one
   has no open blocker (exit 1). Take that finding out of `blocked`: it returns to normal
   handling. When the read fails (exit 3 or 4), retry the append as for any other
   external failure. Never drop a finding from `blocked` for that.
2. In T3, take the current cycle run's ID from
   `t3_thread_read` (`thread.activeRunId` for this thread) and set `t3_run_id`
   on the record. This records the cycle author's run reference for review
   when joining outcomes to model and effort. Omit the field when the runtime
   supplies no current run ID or the thread ID starts with `import:`. Imported
   IDs can contain a native session ID.
   Run the scoreboard here when live-check did not run this cycle (an aborted
   cycle), so every record carries one.
3. Run `uv run python scripts/factory/improvement_loop.py ledger --append <record.json>
   --claim-at <started_at>`, with the `started_at` that `claim` printed. An aborted
   record from intake step 5 has no claim: leave out `--claim-at` there. The append
   refuses (exit 1) when another run's claim owns the cycle or a record for this cycle number
   exists: another run owns the cycle, so end this cycle without a second try.
   When it exits 3, run it again, up to 2 times. When it still fails, end the
   cycle. The claim then has no record after it, and once it is older than twice
   `config.cadence_minutes` the ledger counts it as one `error` cycle in the abort
   streak. The `orphaned_claims` field of `ledger` lists them. A claim that expired while
   a loop PR waited for the ruling on a dispute from the claim's window does not count
   (`prompts/grade-ruling.md`).
   After the append succeeds, for each `live_checked` entry with `moved` true,
   find the `pending_live_checks` entry with the same `pr` (from the fresh `ledger`
   read after the claim). Its `issue` and `pre_count` name the issue to close.
   Comment the PR and both counts on that issue and close it as completed. Write "failures
   went down after the merge". Never write that the fix worked or caused it, here or in the
   ledger record: a count cannot show the cause. The counts
   are `pre_count` and `post_count`. When the `recurrence` command measured the entry,
   they are its `before` and `after`, each with its `total_runs`. When the entry's `friction_key` is not empty, do the same on each
   other open issue whose `friction-key` marker equals that key exactly and that
   was created before the entry's `merged_at`. An empty key matches no other issue. Leave an issue created after
   `merged_at` open: it is new evidence, and the next cycle sees it as ready if it
   still qualifies. Live-check never closes it: the issue stays the evidence until a
   record lists the entry. When a close fails, leave the issue open; the record
   already lists the entry, so no later cycle measures it again.
4. A cycle with no ready finding, no measurable live check, and no unrecorded
   merge never claims. Unrecorded merges are work: record them and end the cycle.
   A cycle with no work ends at intake. It is a no-op: it appends no ledger record and
   posts no claim. Its only change is the label and comment that `intake-sync` makes.
   When `intake-sync` reports no action and the cycle has no work, it posts nothing to
   any thread and reports nothing. A cycle that only blocked findings appends a `no-pr`
   record with an empty `worked` list and its `blocked` list. The abort streak skips
   such a record. A cycle that also worked a finding keeps it in `worked` and counts.
   `ledger --append` decided that once, when it verified an open blocker on
   each listed finding. A blocker that closes later does not change it. A cycle that only measured shipped fixes appends a
   `no-pr` record with an empty `worked` list and its `live_checked` list. The
   abort streak skips such a record. A claim is superseded by the next ledger
   record, so a claimed cycle always ends in a record, except a wait for a grade ruling. Outcome `error` covers
   every error exit in `prompts/candidate.md` (check-paths exit) and
   `prompts/ship.md` (check-paths exit and merge exit), and a failed prerequisite link
   in `prompts/prerequisite.md`: a cycle that claimed a
   finding and could not finish for a tool or merge failure. It carries no PR
   links, marks no finding attempted, and the abort streak counts it like `no-pr`.
5. When the ledger reports the abort streak reached, state that plainly in the
   T3 thread and stop the schedule.
6. Resume. The loop never appends a `resumed` record. Only an operator does, after
   an abort: a person, or an agent that acts on a person's written directive to
   resume. The record has the next cycle number, the time of the resume as
   `started_at`, empty `worked` and `prs`, outcome `resumed`, and a `scoreboard`.
   Append it with `ledger --append` and no `--claim-at`. The append refuses it (exit 1)
   unless the ledger reports `abort` true, and while a claim is active. The ledger reader
   ignores a `resumed` record with a non-empty list. Only hosts that run this version or
   later may write to the ledger after a resume: an older host ignores the record. A `resumed` record stops the streak walk, so
   the next two worked cycles with no PR abort again. Start the schedule again only
   after a `ledger` read shows `abort` false.
