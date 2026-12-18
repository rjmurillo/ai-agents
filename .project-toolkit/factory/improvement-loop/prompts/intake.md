# Stage: intake

Goal: build this cycle's work queue and read the loop state.

1. Run `uv run python scripts/factory/improvement_loop.py queue`. It lists the
   open issues with the `issue_label` from `blueprint.yaml` and sorts them into
   `ready`, `below_threshold`, `unparsed`, and `attempted`.
2. Run `uv run python scripts/factory/improvement_loop.py ledger`. It reads the
   ledger issue and reports the last cycle number, the abort streak,
   `claimed_at`, and `claim_active`. If `claim_active` is true, another run holds
   the cycle: end this cycle and record nothing.
3. When the queue has a ready finding and `claim_active` is false, run
   `uv run python scripts/factory/improvement_loop.py claim`. If it exits 1,
   another run claimed first: end this cycle and record nothing. When the queue
   has no ready finding, do not claim.
4. For each `below_threshold` finding with no earlier loop comment, post one
   comment: the failed-run count, the threshold (`min_failed_runs`), and that
   the loop acts when the count reaches the threshold. Do not mark it attempted.
5. For each `unparsed` finding, read the issue. If it states a failed-run count
   and a measured cost in prose, use them. If it does not, comment that the
   finding needs both and skip it.

Output: the ready findings in ranked order, and the ledger state.

Rules:

- Do not invent a finding. An empty queue is a valid result.
- Do not label or edit another author's issue body.
