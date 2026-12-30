# Stage: gate

Goal: decide whether the fix measurably improves the metric.

The fix passes only when all of these hold:

1. The difference between candidate and baseline is larger than the noise floor,
   in the direction the hypothesis predicted.
2. No held-out case regresses.
3. For a change that adds cost: a higher pass rate at a cost ratio at or below
   `comparable_cost_ratio_max`, or an equal pass rate at or below
   `lower_cost_ratio_max`. Parity at about twice the cost fails.
4. The repository checks pass: `uv run python scripts/validation/pre_pr.py`, run as a
   job (`prompts/long-job.md`). A check that stopped only at its time limit is not a
   fail: that prompt says what to do. It never replaces conditions 1 to 3.
   First install the locked tools of these checks. Without them a check reports a missing
   tool, not your fix: `npm ci --ignore-scripts` and
   `npm ci --prefix scripts/ci/anti_slop_ts --ignore-scripts`. When one of them fails, run
   it again, once. When it fails again, take the host exit of `prompts/long-job.md` and
   do not run the checks: a dead network or registry says nothing about the fix.

On a fail: mark the finding attempted as below. Its one comment, posted only after the
claim check passes, carries the eval name, the before and after numbers, the run counts,
and the noise floor (history only). Open no PR. Take the next ready finding, or go to
record with outcome `no-pr` when no ready finding is left.

Mark attempted: first pass the claim check in `prompts/claim-check.md`. When it fails,
stop and end the run with no record. Then run
`uv run python scripts/factory/improvement_loop.py mark-attempted --issue <number>`.
When it exits non-zero, go to record with outcome `error`. After the label is set, post
one comment with the numbers or paths (history only). The label comes first because it
is the state: a lost comment loses history, never the attempted state.
The `friction:attempted` label is the state. No comment text decides it.
