# Stage: gate

Goal: decide whether the fix measurably improves the metric.

The fix passes only when all of these hold:

1. The difference between candidate and baseline is larger than the noise floor,
   in the direction the hypothesis predicted.
2. No held-out case regresses.
3. For a change that adds cost: a higher pass rate at a cost ratio at or below
   `comparable_cost_ratio_max`, or an equal pass rate at or below
   `lower_cost_ratio_max`. Parity at about twice the cost fails.
4. The repository checks pass: `uv run python scripts/validation/pre_pr.py`.

On a fail: mark the finding attempted. Post a comment that contains
`config.attempt_marker`, the eval name, the before and after numbers, the run
counts, and the noise floor. Open no PR. Take the next ready finding, or go to
record with outcome `no-pr` when no ready finding is left (outcome `pr` when
this cycle already merged one).
