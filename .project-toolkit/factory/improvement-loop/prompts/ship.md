# Stage: ship

Goal: carry a gated fix to a verified merge.

The user is out of the loop. The end state is a merged PR. Full-send rules
apply: merge at the exact reviewed head, no admin bypass, no weakened CI, no
merge queue, no force-push, no `--no-verify`.

Run every `git push` as a job (`prompts/long-job.md`): it can wait for hours in the host queue.
When the gate went on after `Count Ratchets` stopped at its time limit, the PR body names it
as `NOT RUN`. Merge only after each of the three required checks that `prompts/long-job.md`
names passed at the merged head.

1. Run `git fetch origin`, then merge the latest `origin/main` into the branch.
   Rerun the eval if the merge changed any file the eval reads, and apply the gate
   decision rule in `prompts/gate.md` to the new numbers. On a fail, take the gate exit
   below and open no PR.
2. Run `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`.
   A non-zero exit blocks the PR: take the check-paths exit below.
3. Open the PR with the `github` skill (`new_pr.py`). The body carries the eval
   name, the before and after numbers, the run counts, the noise floor, the eval
   commit, what the baseline registered (the exact eval command, the case set, the held-out
   cases, the model pin, and the repetitions), `Refs #<issue>`, and the line `Loop claim: <started_at>` with the time that
   `claim` printed. Give the PR the label `config.ledger_label`
   (`factory-loop`) and put this marker on its own line in the body:
   `<!-- factory-loop:ship {"issue": <number>, "friction_key": "<key or empty>",
   "pre_count": <failed_runs>} -->`. The marker and the label let a later cycle
   find the merge if this one loses its record. In T3, link the PR as your next call: a
   later cycle finds an open PR only by this link. Never write `Closes` or `Fixes`: the issue stays
   open until live-check measures the fix.
4. Watch the PR in T3. Run a fresh `review`. Fix real findings and red
   checks. When `Grade with the base tests (blocking)` is red, follow
   `prompts/grade-ruling.md` first. Only a ruling from outside the loop can accept a test
   edit. A wait for it uses no round. After every fix you push during review:
   - Merge the latest `origin/main` first, then rerun `check-paths` as in step 2.
     A non-zero exit blocks the merge: take the check-paths exit below. When that
     merge changed any file the eval reads, rerun the eval and apply the gate
     decision rule in `prompts/gate.md`; on a fail, close the PR, mark the finding
     attempted with the new numbers, and take the gate exit below.
   - After a fix that changes behavior, rerun the same eval and apply the gate
     decision rule in `prompts/gate.md` to the new numbers. Merge only when the
     revised candidate still passes the gate. When it fails, close the PR, mark the
     finding attempted with the new numbers, and take the gate failure exit below. Do not merge.
   - Update the PR body so its numbers are the ones for the head you will merge.
5. Right before `merge_pr.py`, fetch and merge the latest `origin/main`. When that
   merge changed any file the eval reads, rerun the eval and apply the gate decision
   rule in `prompts/gate.md`; on a fail, close the PR, mark the finding attempted
   with the new numbers, and take the gate exit below. Then rerun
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

Exits. Never record outcome `pr` without a verified merge on `origin/main`. A run that
took a PR over goes to record at each exit, also where an exit names the next ready finding.

- Gate exit: when a re-run eval fails the gate, close the PR if one is open, mark the finding attempted with the new numbers, then take the next ready finding, or go to record with outcome `no-pr`
  when no ready finding is left.
- Check-paths exit: when `check-paths` exits non-zero in step 2, 4, or 5, do not
  merge. Read the `reason` field of its JSON and the `offending` list. Do not parse
  the message.
  - Exit 1 with a non-empty `offending` list, or `reason` `merge_conflict`: close the
    PR, then mark the finding attempted with the offending paths, then take the next ready
    finding, or go to record with outcome `no-pr` when no ready finding is left.
  - Exit 1 with `reason` `stale_ref`: leave the PR open, run `git fetch origin`, and
    run `check-paths` again, up to 2 times. Do not mark the finding attempted.
  - Exit 2 or 3: leave the PR open and run `check-paths` again, up to 2 times.
  - Any other exit 1 (no offenders and no `reason`, such as a base that is `HEAD` or
    not an ancestor), or a retry limit reached: close the PR with a comment that names the exit, mark nothing, and
    go to record with outcome `error`. The finding stays ready, so a later cycle
    opens a fresh PR. An `error` record counts toward the abort
    streak like `no-pr`: the cycle made no PR.
- Merge exit: before deciding, read the PR state with the `github` skill. When
  GitHub reports the PR `MERGED` and its merge commit is on `origin/main`, the fix
  shipped: take the normal path (build the shipped entry, outcome `pr`), whatever
  `merge_pr.py` returned. Only a PR that is not merged takes this exit. When
  `merge_pr.py` exits non-zero, the merge commit is not on
  `origin/main`, or checks or review are still red after 3 rounds of fixes, close
  the PR with a comment that names the cause, mark nothing, and go to record with
  outcome `error`. The finding stays ready.

Mark attempted: first pass the claim check in `prompts/claim-check.md`. When it fails,
stop and end the run with no record. Then run
`uv run python scripts/factory/improvement_loop.py mark-attempted --issue <number>`.
When it exits non-zero, go to record with outcome `error`. After the label is set, post
one comment with the numbers or paths (history only). The label comes first because it
is the state: a lost comment loses history, never the attempted state.
The `friction:attempted` label is the state. No comment text decides it.

Missing prerequisite: when this stage finds that the finding cannot proceed without
something that does not exist yet, follow `prompts/prerequisite.md`. It reuses a
prerequisite that already exists, files one only when none does, and links it with a
blocked-by dependency. Never mark the finding attempted. Before you go to record, close an
open PR with a comment that names the prerequisite: a later cycle takes an open one over.
