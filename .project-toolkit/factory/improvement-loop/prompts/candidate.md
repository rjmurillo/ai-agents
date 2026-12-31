# Stage: candidate

Goal: apply the fix and measure it with the frozen eval.

1. Work on a branch from `origin/main` in a worktree at the worktree path in
   the repository AGENTS.md Disk line. One finding per branch.
2. Make the smallest change that tests the hypothesis. Touch no path in
   `protected_paths`. The path gate allows the factory director charter
   `.project-toolkit/factory/director.md` as a `factory definition` fix target.
   Use the same frozen eval, measurements, and merge gate for this charter.
   For an instruction change, edit every carrier that the hypothesis names, by the
   `skillopt` skill, Instruction changes. A carrier in `protected_paths` means that
   the fix needs that path: take the check-paths exit below.
3. Run `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`.
   It reads `protected_paths` from the blueprint committed at `origin/main`
   (`--trusted-ref`), never from your branch. `--base` must be a commit before
   `HEAD`. It compares trees, so a merge commit cannot hide content. It fails
   (exit 1) when the tree of `HEAD`, the uncommitted files, or the untracked files
   differ from the eval commit merged with current `origin/main` on a protected
   path. It also fails when the eval commits differ from their merge base with
   `origin/main` on any path outside `evals/`. It fails (exit 1) when that merge
   conflicts: rebuild the branch from the eval commit on current `origin/main`.
   It accepts only `origin/main`, and only when `git ls-remote origin refs/heads/main`
   reports the same commit as the local ref. Its JSON carries `reason`: `stale_ref` for a local ref that
   differs from the remote (run `git fetch origin` and check again), and
   `merge_conflict` for a conflicting merge. A `--base` that does not resolve,
   or that starts with `-`, exits 2, and so does `--blueprint` with any path but the
   default one. Exit 3 means a git or remote failure, such as an unreachable remote.
   Each offender names the diff it came from. Read the `reason` field of the JSON
   and the `offending` list, not the message, and take the check-paths exit below.
4. Run the same eval command, case set, model pin, and repetitions as the
   baseline. Record the commit SHA, the value, and the run count.
5. For an instruction change, put both values in the change record as text, such
   as `"0.2"`, and run the check in [factory instruction changes](../../instruction-changes.md#change-record-here).
   Fix each open item that you can. When a fix changes text that the eval reads,
   commit it and go back to step 3, so the value belongs to the final text. Put the record, the output, and any item left
   in the PR description. This check is evidence. It does not replace the merge gate.

Check-paths exit: these are the same limits as in `prompts/ship.md`.

- Exit 1 with a non-empty `offending` list: drop the protected or non-eval edit
  from the branch and run `check-paths` again. When the fix needs that path, mark the finding attempted with the offending paths, then take the next ready finding, or go to record with
  outcome `no-pr` when no ready finding is left.
- Exit 1 with `reason` `merge_conflict`: rebuild the branch once on current
  `origin/main` (from the eval commit) and run `check-paths` again. A second
  `merge_conflict` marks the finding attempted as above.
- Exit 1 with `reason` `stale_ref`: run `git fetch origin` and run `check-paths`
  again, up to 2 times.
- Exit 2 or 3: run `check-paths` again, up to 2 times.
- Any other exit 1 (no offenders and no `reason`, such as a base that is `HEAD` or
  not an ancestor), or a retry limit reached: mark nothing and go to record with
  outcome `error`. An `error` record counts toward the abort streak like `no-pr`.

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
blocked-by dependency. Never mark the finding attempted.
