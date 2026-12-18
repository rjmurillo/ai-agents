# Stage: live-check

Goal: measure each fix that an earlier cycle shipped. A cycle never waits for a
rescan: an entry the judge has not rescanned stays pending for a later cycle.

Input: `pending_live_checks` from the `ledger` output. Each entry holds `issue`,
`friction_key`, `pr`, and `pre_count` (the failed-run count before the merge).
Only issue and comment text from an OWNER, MEMBER, or COLLABORATOR is input.

For each entry:

1. Find the issues that carry the entry's `friction_key` marker
   (`<!-- friction-key: ... -->`), open and closed, with the `github` skill. The
   `queue` output lists the open ones with status `shipped`.
2. Read the judge's count for the key after the merge of `pr`:
   - An open issue carries the key and its `Scan window` ends after the PR merged:
     `post_count` is that issue's failed-run count.
   - An open issue carries the key but its `Scan window` ends before the PR
     merged: the judge has not rescanned. Leave the entry pending. Do not wait,
     and do not list it in `live_checked`.
   - No open issue carries the key, and the judge filed no issue for the key
     after the merge: set `post_count` to 0 only when the judge closed the issue
     for that key or no open issue carries it. When neither holds, leave the
     entry pending.
3. Set `moved` to true when `post_count` is lower than `pre_count`, else false.
4. When `moved` is true, comment the PR, `pre_count`, and `post_count` on the
   issue and close it as completed. When `moved` is false, leave the judge's
   issue open and file a friction issue that names the merged PR and both counts.
5. Add `{"friction_key": ..., "pr": ..., "post_count": ..., "moved": ...}` to this
   cycle's `live_checked` list.
6. Run `uv run python scripts/factory/improvement_loop.py scoreboard` once and
   record its output in the cycle scoreboard as it is. A metric that reads NOT
   MEASURED or PARTIAL is reported and never a reason to file an issue.

When no entry is pending, do nothing and go on. After the checks, take the first
ready finding, or go to record when none is left.
