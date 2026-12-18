# Stage: candidate

Goal: apply the fix and measure it with the frozen eval.

1. Work on a branch from `origin/main` in a worktree at the worktree path in
   the repository AGENTS.md Disk line. One finding per branch.
2. Make the smallest change that tests the hypothesis. Touch no path in
   `protected_paths`.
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
   Each offender names the diff it came from.
4. Run the same eval command, case set, model pin, and repetitions as the
   baseline. Record the commit SHA, the value, and the run count.
