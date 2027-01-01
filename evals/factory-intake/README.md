# factory-intake

Measures how the factory improvement loop reads its friction queue. A frozen snapshot of
the open `friction` issues goes through `build_queue` of the checkout the runner lives in.
The same runner and snapshot measure an old commit and a new one.

## What it counts

- Issues per status: `untrusted`, `shipped`, `attempted`, `blocked`, `unmeasured`,
  `needs_format`, `below_threshold`, `outside_cause`, `ready` (statuses `blocked`,
  `unmeasured` and `needs_format` exist after the native-state change; before it the queue
  had `unparsed`; `outside_cause` exists after the outside-cause change).
- Per issue: the status, the gate path (`count` or `rate`), the failed and total runs, and
  the fields a `needs_format` issue lacks.
- `comment_derived_states`: statuses that came from a comment, that is an `attempted`
  issue without the `friction:attempted` label. The queue reads no comments after the
  change, so the count is 0 by construction.

## Fixture

`fixtures/snapshot-2026-12-18.json` was captured 2026-12-18T07:00:53Z from the live repo
before the remediation. It holds 18 open friction issues, their labels, their dependency
summaries and their comments, so a commit that still reads comments can run it.

## Run

```bash
uv run python scripts/eval/eval_factory_intake.py \
  --snapshot evals/factory-intake/fixtures/snapshot-2026-12-18.json --format human
```

`--format json` prints the same data as JSON. Exit code 0 is success, 2 an unreadable
snapshot.

## Baseline

Commit 1ce8a80b6f (main, the PR 8208 merge), snapshot 2026-12-18:

- ready: 0 (commit 1ce8a80b6f, snapshot 2026-12-18).
- below_threshold: 5 (commit 1ce8a80b6f, snapshot 2026-12-18). Issue 8186 sits here at 7
  failed runs.
- unparsed: 8, issues 8200 to 8207, with no problems and no field named (commit 1ce8a80b6f,
  snapshot 2026-12-18).
- attempted: 5, issues 8181, 8182, 8183, 8187 and 8198, all from attempt-marker comments
  (commit 1ce8a80b6f, snapshot 2026-12-18).
- comment_derived_states: 5 (commit 1ce8a80b6f, snapshot 2026-12-18).

## After

Commit f37618a862, snapshot 2026-12-18:

- ready: 5 (commit f37618a862, snapshot 2026-12-18). Issue 8186 is ready by the rate path
  at 7 failed of 7 runs. Issues 8181, 8182, 8183 and 8187 are ready by the count path:
  their `friction:attempted` label is absent in the snapshot, so the old comment marker no
  longer holds them.
- below_threshold: 4 (commit f37618a862, snapshot 2026-12-18). Issue 8189 has 7 sessions
  and no run total, so it stays on the count path. Issues 8193, 8194 and 8195 have 1 failed
  run each.
- needs_format: 9 (commit f37618a862, snapshot 2026-12-18). Issues 8198 and 8200 to 8207
  each name `## Evidence: failed_runs (or sessions, scored_sessions)` and
  `## Measured cost: a line with a known unit`.
- attempted: 0, blocked: 0, unmeasured: 0, shipped: 0, untrusted: 0 (commit f37618a862,
  snapshot 2026-12-18).
- comment_derived_states: 0 (commit f37618a862, snapshot 2026-12-18), by construction: the
  queue reads no comments.

## Live after remediation

Commit 23d618f0cf, live queue read 2026-12-18T08:04:58Z, after 8198 got its blocked-by link to
8209 and 8181, 8182, 8183 and 8187 got the `friction:attempted` label. This read is
not frozen: the judge's backfill of 8200 to 8207 changes it later.

- ready: 1 (commit 23d618f0cf, 2026-12-18T08:04:58Z). Issue 8186 by the rate path, 7 of 7.
- attempted: 4 (commit 23d618f0cf, 2026-12-18T08:04:58Z). Issues 8181, 8182, 8183 and 8187, from
  the `friction:attempted` label.
- blocked: 1 (commit 23d618f0cf, 2026-12-18T08:04:58Z). Issue 8198, from its open blocked-by
  dependency on 8209.
- unmeasured: 1 (commit 23d618f0cf, 2026-12-18T08:04:58Z). Issue 8209.
- below_threshold: 4 (commit 23d618f0cf, 2026-12-18T08:04:58Z). Issues 8189, 8193, 8194 and 8195.
- needs_format: 9 (commit 23d618f0cf, 2026-12-18T08:04:58Z). Issues 8200 to 8207 and 8210, each
  naming the two missing fields.
- comment_derived_states: 0 (commit 23d618f0cf, 2026-12-18T08:04:58Z).

## Live after the judge backfill

Commit f37618a862, live queue read 2026-12-18T08:46:38Z, after the judge rewrote 8200 to
8207 in schema v1 with `cost: unmeasured` and the `friction:unmeasured` label. The read
holds 20 issues and reads no comments.

- ready: 1 (commit f37618a862, 2026-12-18T08:46:38Z). Issue 8186 by the rate path, 7 of 7.
- attempted: 4 (commit f37618a862, 2026-12-18T08:46:38Z). Issues 8181, 8182, 8183 and 8187.
- blocked: 1 (commit f37618a862, 2026-12-18T08:46:38Z). Issue 8198, blocked by 8209.
- unmeasured: 9 (commit f37618a862, 2026-12-18T08:46:38Z). Issues 8200 to 8207 and 8209.
- below_threshold: 4 (commit f37618a862, 2026-12-18T08:46:38Z). Issues 8189, 8193, 8194 and 8195.
- needs_format: 1 (commit f37618a862, 2026-12-18T08:46:38Z). Issue 8210, naming the
  `failed_runs` Evidence line and a Measured cost line with a known unit.
- comment_derived_states: 0 (commit f37618a862, 2026-12-18T08:46:38Z).
