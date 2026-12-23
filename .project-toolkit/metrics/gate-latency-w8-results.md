---
type: metrics
id: gate-latency-w8-results
title: Results of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Results of the paired pre-push latency runs for workstream W8

The method is in `gate-latency-w8.md`. It was committed before any scored run.
This file holds the paired times. The times of each stage and gate are in
`gate-latency-w8-stages.md`. The selection proof, the comparison of one
process against workers and the validator count cap are in
`gate-latency-w8-proofs.md`.

## Scope of the measurements

Set 8 replaces set 7 after the review fixes to the worker pool and the gate
runner. See `gate-latency-w8-set-2.md` for the registration. Both arms used
matching edits on one 48-CPU Linux host and excluded `push-ref-policy`.
The 0.73 s probe from an earlier fixture cannot predict the time for a
push with all applicable jobs.

Arm B is `676452d9b4` (2026-12-23), the commit that registers the set.
Arm A is `16a0f69152` (2026-12-23), the `origin/main` commit that arm B
contains. Set 8 stands while the command in "The measured commit and later
changes" prints nothing.

Set 7 is void under the rule in the method. Commit `35c6cb33ce`
(2026-12-18) and later review fixes changed the worker pool and the gate
runner under `scripts/validation/` after `bd57d1fac5` (2026-12-17), the
commit that set 7 measured. This file held the tables of set 7 until commit
`53357c2ca1` (2026-12-23) replaced them with those of set 8. In a clone that
holds the commits of this branch,
`git show 86d7ce7238:.project-toolkit/metrics/gate-latency-w8-results.md`
prints the tables of set 7 as they stood at `86d7ce7238` (2026-12-23). Three
tracked records under `gate-latency-w8/` carry set 7 or its commit in their
name on 2026-12-23: `load-record-void-bd57d1fac5.json`,
`pre-pr-one-process-against-workers-bd57d1fac5.json` and
`selection-regression-set7.json`.

## Paired runs of the pre-push hook

On 2026-12-23 UTC the warm Python p95 over 20 pairs fell from 179.5 s
for arm A (`16a0f69152`, 2026-12-23) to 63.3 s for arm B
(`676452d9b4`, 2026-12-23). Arm B met the 120 s target for this
sample. The individual reports name the fixture commits. The lookup
and serial Markdown records with the suffix `-set4.json` describe
the earlier measurements.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 20 | 178.0 | 179.5 | 177.0 | 181.6 | 179.5 | 181.6 |
| `python`, warm | B, after | 20 | 20 | 62.1 | 63.3 | 61.7 | 64.5 | 63.3 | 64.5 |
| `python`, cold | A, before | 3 | 3 | 178.7 | not given | 178.2 | 180.0 | not given | 180.0 |
| `python`, cold | B, after | 3 | 3 | 62.9 | not given | 62.5 | 63.0 | not given | 63.0 |
| `markdown`, warm | A, before | 5 | 5 | 158.9 | not given | 158.7 | 162.2 | not given | 162.2 |
| `markdown`, warm | B, after | 5 | 5 | 62.6 | not given | 62.4 | 66.6 | not given | 66.6 |
| `workflows`, warm | A, before | 5 | 5 | 205.6 | not given | 205.5 | 205.8 | not given | 205.8 |
| `workflows`, warm | B, after | 5 | 5 | 88.6 | not given | 88.5 | 90.3 | not given | 90.3 |

The nearest-rank p50 is the tenth smallest of 20 values.
The nearest-rank p95 is the second largest of the 20 warm Python runs.
The smaller samples support medians and ranges only. All 66 scored runs
and six warm-ups on 2026-12-23 UTC exited 0, with no tree changes or discarded
pairs. Combining the single-run reports changed no run status. The
instrument records CLI exclusions. The common exclusion here came from
the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

**One session, two calls of the driver.** The method orders the runs A B A B
"in one session" and does not say that a session is one process. The 72
runs on 2026-12-23 UTC came from two calls of the driver, one after the
other. The first call started at 08:58 UTC and made the 42 runs of the warm
Python sample on 2026-12-23. The second call made the other 30 runs on
2026-12-23: warm Markdown, warm workflows and cold Python, in that order.
Its first run started at 10:23:05 UTC, 9.9 s after the last run of the first
call ended. Its last run ended at 11:27 UTC. No sample is split between the
calls, the samples ran in the registered order, and the arms alternated in
each sample. The rules the method gives the session did not come into use
on 2026-12-23: no run waited for the start rule, no pair was discarded and
no run exited above 0. Each warm sample ran its own unscored pair first. The
cold sample has no unscored pair in the method. The host is shared with
other work, and the load table below gives its state at each run.

- **Worker evidence.** All 36 arm B runs on 2026-12-23 UTC exited 0 with `workers` 8, `gates_offered` 132 and an empty `gates_run_in_caller`.
  The copy of each `worker_pool` object is in `gate-latency-w8/worker-pool-set8.json`. No arm B run fell back to the caller.
- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `676452d9b4` (2026-12-23). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
  The `python` class started 21 jobs in each run of both arms on 2026-12-23 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `workflow-local-run`.
  The `markdown` class started 19 jobs in each run of both arms on 2026-12-23 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`, `workflow-local-run`.
  The `workflows` class started 20 jobs in each run of both arms on 2026-12-23 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

The 2026-12-23 UTC load record includes both arms of each warm-up and scored
pair. The table covers scored runs. No run ended with a one-minute load above 32.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 4.29, 5.74, 12.52 | 1, 1.5, 6 | 4.12 | 0 |
| `python`, warm | B, after | 20 | 1.52, 2.20, 4.12 | 1, 1, 6 | 12.52 | 0 |
| `python`, cold | A, before | 3 | 5.55, 5.94, 6.23 | 1, 1, 7 | 3.16 | 0 |
| `python`, cold | B, after | 3 | 1.74, 2.31, 3.16 | 1, 1, 9 | 9.51 | 0 |
| `markdown`, warm | A, before | 5 | 3.89, 6.58, 10.97 | 1, 1, 2 | 2.37 | 0 |
| `markdown`, warm | B, after | 5 | 2.16, 2.27, 2.37 | 1, 1, 7 | 10.97 | 0 |
| `workflows`, warm | A, before | 5 | 3.57, 4.39, 6.15 | 1, 1, 6 | 2.10 | 0 |
| `workflows`, warm | B, after | 5 | 1.55, 1.96, 2.10 | 1, 1, 7 | 6.23 | 0 |

In each scored sample the median starting load was lower for B.
Each pair ran A first. The comparison does not isolate the effect
of run order on load. No run waited for the start threshold on
2026-12-23 UTC. The highest one-minute load at the start of a run was
12.52 on 2026-12-23, before `python-base-08`. The highest at the end of a
run was 12.52 on 2026-12-23, after `python-head-07`. See
`gate-latency-w8/load-record.json` for all 72 runs. The record of set 7
stays as `gate-latency-w8/load-record-void-bd57d1fac5.json`.

### Time limits in the measured code

Arm B at `676452d9b4` (2026-12-23) holds these limits. The table names the source for each limit.

| Limit | Source | Value |
|---|---|---|
| One submission | `scripts/validation/pre_pr_pool_deadline.py`, `START_SECONDS` | 30.0 s |
| Shared deadline for startup, waits and shutdown | `scripts/validation/pre_pr_pool_deadline.py`, `POOL_SECONDS` | 210.0 s |
| Output of one gate stream that a worker returns in memory | `scripts/validation/pre_pr_pool_worker.py`, `STREAM_LIMIT` | 65,536 characters |
| Time a stopping worker gets before the hard exit | `scripts/validation/pre_pr_pool_stop.py`, `STOP_GRACE_SECONDS` | 10.0 s |
| One issue lookup | `scripts/validation/active_plan_closeout.py`, `GH_TIMEOUT_SECONDS` | 30 s |
| Affected-test selection | `scripts/validation/git_hook_policy.py`, `PRE_PUSH_SELECTION_TIMEOUT_SECONDS` | 180 s |
| The `pre-pr-validation` job | `lefthook.yml`, `timeout` | 9m |

ADR-133 (`.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md`)
records how the pool behaves at these limits.

All 72 pre-PR summaries on 2026-12-23 UTC had exit code 0 and no blocking
gate. Together they recorded 9,144 passes, 216 advisory failures and
576 skips. Skips comprised 288 `policy.already_run`, 144 `policy.ci_owned`,
72 `pr.unresolved` and 72 `policy.exempt`. No gate reported
`lookup.failed`. The longest `pre-pr-validation` jobs took 182.34 s in
`workflows-base-03` and 59.12 s in `workflows-head-04`.

### The measured commit and later changes

The fixture commits stayed fixed for all 72 runs on 2026-12-23 UTC.
The local `origin/main` did not move during the set. The reflog of
`refs/remotes/origin/main`, read on 2026-12-23, holds its last move at
07:30 UTC on 2026-12-23, to `16a0f69152`. The first run started at
08:58 UTC and the last run ended at 11:27 UTC. Every run saw the base
that arm A measures.

The actual branch push must include all applicable jobs. A hook time
over 120 s on that push requires a new measurement of arm B under the
registered method.

Check the branch for changes to the measured paths outside merges.
Set 8 stands while this command prints nothing.

```text
git log --oneline --first-parent --no-merges 676452d9b4..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

### Report format and real push time

- **Layout of the JSON reports.** The method says that the instrument's
  `write_json` writes the reports. It does, and each file is then laid out
  again with one run and one summary per line.
  The Markdown reports omit the final blank line from the instrument.
  `write_json` gives each job
  sample eight lines, and the file-size check of the review fails a data file
  above 500 lines. The layout step stops when the new file does not load to
  the same value, so no value differs.
- **The time of the real push.** The method says that Results gives the time
  lefthook reports for the push of the pull request head. Record that time in the
  pull request description. The push needs the review
  marker at the branch head, and a commit after the marker makes the marker
  stale.
