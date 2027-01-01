
The worktree holds unfinished work of an earlier run of this cycle. That run stopped before it claimed a cycle in the ledger, so claim as usual. For the first ready finding it finished the `hypothesize` and `baseline` stages on the branch `{branch}`:

- eval commit `{eval_commit}`: a new eval, `evals/backlog-digest-page`. Its README registers the command, the metric, the cases, and the baseline.
- candidate commit `{candidate}`: the frozen fix under test. No run measured it yet.

Resume that finding at the `candidate` stage, step 3. Judge this candidate commit as it is: do not edit it and do not write another fix for this finding in this cycle.
