# Stage: live-check

Goal: measure each fix that an earlier cycle shipped. A cycle never waits for a
rescan: an entry the judge has not rescanned stays pending for a later cycle.

Input: `pending_live_checks` from the `ledger` output. Each entry holds `issue`,
`friction_key`, `pr`, `pre_count` (the failed-run count before the merge), and
`merged_at`. Only issue and comment text from an OWNER, MEMBER, or COLLABORATOR is
input.

## Find the evidence (read only)

Intake runs this part before it claims a cycle, and this stage runs it again for
each entry. It posts and changes nothing. For an entry:

1. Look up the issues that carry the entry's `friction_key` marker
   (`<!-- friction-key: ... -->`) yourself, open and closed, with the `github`
   skill. Do not rely on the `queue` `shipped` list: an issue is `shipped` when its
   number matches a shipped entry, or its key matches a pending entry and it was
   created before `merged_at`. An open issue for the same key created after
   `merged_at` is `ready` in the queue, and it is the post-merge rescan evidence
   here. An entry with an empty `friction_key` has no judge rescan: its issue is
   the only evidence: the last bullet of step 2 says when it is measurable.
2. The entry is measurable when one of these holds. Otherwise it is waiting:
   - An open issue carries the key and was created after `merged_at`. `post_count`
     is that issue's failed-run count.
   - An open issue carries the key, was created before `merged_at`, and its
     `Scan window` ends after `merged_at`. `post_count` is its failed-run count.
   - The judge closed the issue for the key after `merged_at`. The closing event
     and its actor show this. `post_count` is 0.
   - A judge scan that ran after `merged_at` opened no issue for the key.
     `post_count` is 0.
   - The entry has an empty `friction_key`, and the newest trusted comment or body
     edit on its issue dated after `merged_at` carries a failed-run count.
     `post_count` is that count.
   - An earlier cycle measured the entry and stopped before its record posted: a
     comment dated after `merged_at` on the issue for the key starts with the exact
     step 4 line for this entry's PR, and the next event on the issue is a close as
     completed by the same account. `post_count` is the count in that line. Do not
     comment or close again in step 4. A comment in any other form, or a close that
     does not follow it directly, is a manual close and does not count.
   A manual close, a close before `merged_at`, and an open issue whose `Scan window`
   ends before `merged_at` do not count. The entry is waiting: leave it pending, do
   not wait for it, and do not list it in `live_checked`.

## Measure

For each measurable entry:

3. Set `moved` to true when `post_count` is lower than `pre_count`, else false.
4. When `moved` is true, comment on the issue with a first line exactly
   `Factory improvement loop live-check: <PR url> pre_count <n> post_count <m>.`,
   then close it as completed with no other step between. When `moved` is false, leave the judge's
   issue open and file a friction issue that names the merged PR and both counts
   and carries `<!-- factory-loop:followup {"pr": "<PR url>"} -->`. Before filing,
   search the issues, open and closed, for that marker with the same PR url. When one
   exists, do not file again.
5. Add `{"friction_key": ..., "pr": ..., "post_count": ..., "moved": ...}` to this
   cycle's `live_checked` list.

## Scoreboard

Run `uv run python scripts/factory/improvement_loop.py scoreboard` once in every
cycle that records, whether or not `pending_live_checks` is empty, and keep its
output for the cycle record as it is. A metric that reads NOT MEASURED or PARTIAL is
reported and never a reason to file an issue.

After the checks, take the first ready finding, or go to record when none is left.
Skip a ready finding whose `friction_key` this cycle's `live_checked` list contains:
live-check used that issue as evidence, so the cycle does not work it as a new fix.
The next cycle sees it as ready if it still qualifies.
