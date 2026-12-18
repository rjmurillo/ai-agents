# Stage: live-check

Goal: check that the merged fix moved the factory numbers, not only the eval.

1. Run `uv run python scripts/factory/improvement_loop.py scoreboard` after the
   window in `scoreboard_window_days` passes, or on the next cycle.
2. Compare the scorer weighted pass rate and the cost per merged PR with the
   values in the ledger before the merge.
3. A metric that reads NOT MEASURED has no source by design. Record it as NOT
   MEASURED in the cycle scoreboard. It is never a reason to file an issue.
4. If a measured metric did not move, file a friction issue that names the
   merged PR and the numbers.
