# Stage: live-check

Goal: check that the merged fix moved the factory numbers, not only the eval.

1. Run `uv run python scripts/factory/improvement_loop.py scoreboard` after the
   window in `scoreboard_window_days` passes, or on the next cycle.
2. Compare the scorer weighted pass rate and the cost per merged PR with the
   values in the ledger before the merge.
3. If neither moved, or a metric reads NOT MEASURED, file a friction issue that
   names the merged PR, the numbers, and the missing source.
