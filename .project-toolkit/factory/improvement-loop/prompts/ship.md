# Stage: ship

Goal: carry a gated fix to a verified merge.

The user is out of the loop. The end state is a merged PR. Full-send rules
apply: merge at the exact reviewed head, no admin bypass, no weakened CI, no
merge queue, no force-push, no `--no-verify`.

1. Merge the latest `origin/main` into the branch. Rerun the eval if the merge
   changed any file the eval reads.
2. Open the PR with the `github` skill (`new_pr.py`). The body carries the eval
   name, the before and after numbers, the run counts, the noise floor, the eval
   commit, and `Closes #<issue>`.
3. Link and watch the PR in T3. Run a fresh `review`. Fix real findings and red
   checks, and measure again after any fix that changes behavior.
4. Merge with `merge_pr.py --expected-head-sha <reviewed head>`. Check that the
   merge commit is on `origin/main`.
