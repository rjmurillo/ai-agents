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

For a `director:` key, use only a trusted director rescan receipt on the
original issue. Require the same key, a window starting at or after
`merged_at`, and the same director mode and action as the baseline. Require
at least the baseline number of opportunities for that action, a recorded
`failed_runs` count for those runs, and links to T3 evidence. An observe-only
receipt cannot measure a live-dispatch finding. The recorded `failed_runs`
is `post_count`, including
when it is explicitly zero. If evidence is incomplete, leave the entry
pending.

For a key of one of these forms, use only the `recurrence` command:

- `scorer:<scorer>:pattern:<pattern>`
- `transcripts:tool-failure:<hash>`
- `actions:red:<workflow>`

The judge refreshes the open issue every cycle, also after the merge, so its body mixes
runs from before and after the merge and is not evidence here. Run:

```bash
uv run --frozen python -m scripts.friction_judge recurrence --key <key> --merged-at <merged_at>
```

The command tests the first 100 runs that started after the merge against all runs of the
7 days before it. Read its output:

- `measurable: false`: leave the entry pending. `reason` says what is missing.
- `measurable: true`: `after.failed_runs` is `post_count`, also when it is zero, and
  `moved` is the verdict. Do not compare with `pre_count`. A `moved` of false says that no
  drop is shown. It does not say that the fix failed: `reason` tells why. A `moved` of true
  says that failures went down after the merge. It does not say that the fix caused it. A finding that is
  too rare to show a drop in 100 runs gets this verdict 1 day after the merge, with
  `most_failures` null.
- A failed command: leave the entry pending.

Apply the rules below to other keys.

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
   - A judge scan whose window started after `merged_at` read the key's source and did
     not see the key. `post_count` is 0. The scan's record on the judge ledger shows
     this: `sources` has `ok` for the source, and the key is not in `duplicates`. The judge
     opens no second issue for a key with an open issue, so "no new issue" alone proves
     nothing. A key in `duplicates` means that the failure continues: leave the entry
     pending and report it.
   - The entry has an empty `friction_key`, and the newest trusted comment or body
     edit on its issue dated after `merged_at` carries a failed-run count.
     `post_count` is that count.
   A manual close, a close before `merged_at`, and an open issue whose `Scan window`
   ends before `merged_at` do not count. The entry is waiting: leave it pending, do
   not wait for it, and do not list it in `live_checked`.

## Measure

For each measurable entry:

3. Set `moved` to true when `post_count` is lower than `pre_count`, else false. When the
   `recurrence` command gave the counts, use its `moved`.
4. When `moved` is true, change nothing on the issue here: record closes it after
   the cycle record posts. A run that stops before its record then leaves the
   evidence as it found it, and the next cycle measures the entry again. When
   `moved` is false, leave the judge's
   issue open and file a friction issue that names the merged PR and both counts
   and carries `<!-- factory-loop:followup {"pr": "<PR url>"} -->`. When the
   `recurrence` command gave the verdict, quote its `reason`, and do not write that the
   fix failed or had no effect. When `most_failures` is null, no count can answer the
   question: file no issue, and quote the `reason` in a comment on the judge's issue. Before filing,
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
