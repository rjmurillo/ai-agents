# Stage: baseline

Goal: freeze an eval that measures the finding's metric, and record the
baseline before any fix.

1. Reuse an eval under `evals/` when one measures the metric. Build one only
   when none does. Candidates: `evals/skill-description-routing` (wrong-route
   rate), `evals/routing-benchmark` (replay of strategies), `evals/skills`
   (skill behavior), and a script that counts retries or failures from records.
2. A new eval lands in its own commit on the fix branch, before the fix. The fix
   commit never edits the eval.
3. Register before the first run: the eval name, the command, the metric, the
   case set, the held-out cases where the count allows, the model pin, and the
   repetitions per arm (at least `min_repetitions_per_arm`).
4. Measure the noise floor: run the unchanged baseline twice (A/A) and use
   `noise_floor` from `_skillopt_trust.py` when the eval has per-case fractions.
   A deterministic eval (no model call) has a floor of zero.
5. Run the baseline at the eval commit. Record the commit SHA, the value, and
   the run count.

Exit: if the A/A difference is too large to compare a fix, or a routing finding
has no replay of real past runs at their recorded state, the eval is a missing
prerequisite. Take the missing-prerequisite step below, with the eval problem as the
prerequisite issue. Take the next ready finding, or go to record with outcome `no-pr`
when no ready finding is left.

Missing prerequisite: when this stage finds that the finding cannot proceed without
something that does not exist yet, file the prerequisite as its own friction issue
in judge schema v1, then run
`python3 .claude/lib/ptk_run.py skills/github/scripts/issue/set_issue_relationship.py
--issue <finding> --relation blocked-by --target <prerequisite>`. Never mark the
finding attempted. Stop work on it, list it in the record's `blocked` list, and do
not list it in `worked`. A cycle that only blocked findings is not a worked `no-pr`.
