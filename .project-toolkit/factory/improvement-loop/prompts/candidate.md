# Stage: candidate

Goal: apply the fix and measure it with the frozen eval.

1. Work on a branch from `origin/main` in a worktree at the worktree path in
   the repository AGENTS.md Disk line. One finding per branch.
2. Make the smallest change that tests the hypothesis. Touch no path in
   `protected_paths`.
3. Run `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`.
   It fails when the fix diff touches a protected path.
4. Run the same eval command, case set, model pin, and repetitions as the
   baseline. Record the commit SHA, the value, and the run count.
