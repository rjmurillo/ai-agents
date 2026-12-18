# factory-intake

Measures how the factory improvement loop reads its friction queue. A frozen snapshot of
the open `friction` issues goes through `build_queue` of the checkout the runner lives in.
The same runner and snapshot measure an old commit and a new one.

## What it counts

- Issues per status: `untrusted`, `shipped`, `attempted`, `blocked`, `unmeasured`,
  `needs_format`, `below_threshold`, `ready` (statuses `blocked`, `unmeasured` and
  `needs_format` exist after the native-state change; before it the queue had `unparsed`).
- Per issue: the status, the gate path (`count` or `rate`), the failed and total runs, and
  the fields a `needs_format` issue lacks.
- `comment_derived_states`: statuses that came from a comment, that is an `attempted`
  issue without the `factory-loop:attempted` label. The queue reads no comments after the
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

Commit 02df970146, snapshot 2026-12-18:

- ready: 0 (commit 02df970146, snapshot 2026-12-18).
- below_threshold: 5 (commit 02df970146, snapshot 2026-12-18). Issue 8186 sits here at 7
  failed runs.
- unparsed: 8, issues 8200 to 8207, with no problems and no field named (commit 02df970146,
  snapshot 2026-12-18).
- attempted: 5, issues 8181, 8182, 8183, 8187 and 8198, all from attempt-marker comments
  (commit 02df970146, snapshot 2026-12-18).
- comment_derived_states: 5 (commit 02df970146, snapshot 2026-12-18).
