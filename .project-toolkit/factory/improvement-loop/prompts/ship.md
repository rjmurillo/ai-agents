# Stage: ship

Goal: carry a gated fix to a verified merge.

The user is out of the loop. The end state is a merged PR. Full-send rules
apply: merge at the exact reviewed head, no admin bypass, no weakened CI, no
merge queue, no force-push, no `--no-verify`.

1. Run `git fetch origin`, then merge the latest `origin/main` into the branch.
   Rerun the eval if the merge changed any file the eval reads.
2. Run `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`.
   A non-zero exit blocks the PR: take the check-paths exit below.
3. Open the PR with the `github` skill (`new_pr.py`). The body carries the eval
   name, the before and after numbers, the run counts, the noise floor, the eval
   commit, and `Refs #<issue>`. Never write `Closes` or `Fixes`: the issue stays
   open until live-check measures the fix.
4. Link and watch the PR in T3. Run a fresh `review`. Fix real findings and red
   checks. After every fix you push during review:
   - Merge the latest `origin/main` first, then rerun `check-paths` as in step 2.
     A non-zero exit blocks the merge: take the check-paths exit below.
   - After a fix that changes behavior, rerun the same eval and apply the gate
     decision rule in `prompts/gate.md` to the new numbers. Merge only when the
     revised candidate still passes the gate. When it fails, close the PR, mark the
     finding attempted with a comment that contains `config.attempt_marker` and the
     new numbers, and take the gate failure exit below. Do not merge.
   - Update the PR body so its numbers are the ones for the head you will merge.
5. Right before `merge_pr.py`, fetch and merge the latest `origin/main`, then rerun
   `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`
   at the reviewed head. It compares the candidate as it applies onto current
   `origin/main`, so the clean merge adds nothing and a file that `origin/main`
   changed after the eval commit is not blamed on the fix. A merge that edits any
   other file shows up as an offender. Merge with
   `merge_pr.py --expected-head-sha <reviewed head>` only when it exits 0. Check
   that the merge commit is on `origin/main`. A non-zero exit takes the check-paths
   exit below.
6. End the cycle here. Do not wait for a rescan. Build the `shipped` entry from
   the finding: `{"issue": <number>, "friction_key": <the finding's friction_key,
   or "" when it has none>, "pr": <PR url>, "pre_count": <the finding's
   failed_runs>, "merged_at": <the PR's merge time, UTC ISO 8601>}`. Go to record
   with outcome `pr`. A later cycle runs live-check for this entry.

Exits. Never record outcome `pr` without a verified merge on `origin/main`.

- Gate exit: when a re-run eval fails the gate, close the PR, mark the finding
  attempted with a comment that contains `config.attempt_marker` and the new
  numbers, then take the next ready finding, or go to record with outcome `no-pr`
  when no ready finding is left.
- Check-paths exit: when `check-paths` exits non-zero in step 2, 4, or 5, do not
  merge. Close the PR if one is open, then act on the exit code.
  - Exit 1 with a non-empty `offending` list, or a merge conflict ("must be
    rebuilt"): mark the finding attempted with a comment that contains
    `config.attempt_marker` and the offending paths, then take the next ready
    finding, or go to record with outcome `no-pr` when no ready finding is left.
  - Exit 1 with no offenders ("run git fetch origin"): run `git fetch origin` and
    run `check-paths` again. Do not mark the finding attempted.
  - Exit 2 or 3 (a usage, git, or remote failure): run `check-paths` again, up to 2
    more times. When it still fails, end the cycle with no attempt marker and go to
    record with outcome `error`. The abort streak ignores an `error` record.
