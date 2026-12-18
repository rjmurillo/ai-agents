# Stage: hypothesize

Goal: state one fix hypothesis for one finding, before any change.

1. Read the issue, its evidence, and every linked item.
2. Find the root cause in the first fix target that explains the evidence, in
   the `fix_targets` order from `blueprint.yaml`. Prefer a root-cause fix in a
   skill, a rule, config, or routing over a one-off patch.
3. Write the hypothesis: the target file, the change, the metric it moves and in
   which direction, and the regression it can cause.
4. Before you change existing code or a constraint, run `chestertons-fence` on it.

Exit: if the cause is outside every fix target, or the fix needs a protected
path from `protected_paths`, comment the reason on the issue, mark it
attempted, and stop work on this finding.
