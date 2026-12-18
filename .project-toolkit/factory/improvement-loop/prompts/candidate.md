# Stage: candidate

Goal: apply the fix and measure it with the frozen eval.

1. Work on a branch from `origin/main` in a worktree at the worktree path in
   the repository AGENTS.md Disk line. One finding per branch.
2. Make the smallest change that tests the hypothesis. Touch no path in
   `protected_paths`.
3. Run `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`.
   It reads `protected_paths` from the blueprint at the merge base of
   `--base` and `origin/main` (`--trusted-ref`), never from your branch.
   `--base` must be a commit before `HEAD`. It fails (exit 1) when a fix commit,
   an uncommitted file, or an untracked file touches a protected path. It also
   fails when any eval commit before `--base` touches a path outside `evals/`.
   Each offender names the diff it came from.
4. Run the same eval command, case set, model pin, and repetitions as the
   baseline. Record the commit SHA, the value, and the run count.
