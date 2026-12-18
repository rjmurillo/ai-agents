# Stage: live-check

Goal: check that the merged fix moved the measured count for its finding.

1. Take the `friction-key` marker from the finding's issue and the failed-run
   count and measured cost the queue reported before the merge.
2. Wait for the friction judge's next scan. Read the issue the judge files or
   updates for the same `friction-key` and read its measured count.
3. Compare the two counts. Set `moved` to true when the count dropped. If the
   judge's next scan shows the count did not drop, file a friction issue that
   names the merged PR and both counts.
4. Run `uv run python scripts/factory/improvement_loop.py scoreboard` and record
   its output in the cycle scoreboard as it is. A metric that reads NOT MEASURED
   or PARTIAL is reported, never a reason to file an issue.
