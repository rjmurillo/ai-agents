# Stage: candidate

Goal: apply the fix and measure it with the frozen eval.

1. Work on a branch from `origin/main` in a worktree at the worktree path in
   the repository AGENTS.md Disk line. One finding per branch.
2. Make the smallest change that tests the hypothesis. Touch no path in
   `protected_paths`.
3. Run `uv run python scripts/factory/improvement_loop.py check-paths --base <eval-commit>`.
   It reads `protected_paths` from the blueprint at the merge base with
   `origin/main` (`--trusted-ref`), never from your branch or from `--base`.
   `--base` must descend from that merge base. It fails (exit 1) when the fix
   diff, including uncommitted and untracked files, touches a protected path.
   It also fails when the eval commits before `--base` touch a protected path
   outside `evals/`. Each offender names the diff it came from.
4. Run the same eval command, case set, model pin, and repetitions as the
   baseline. Record the commit SHA, the value, and the run count.
