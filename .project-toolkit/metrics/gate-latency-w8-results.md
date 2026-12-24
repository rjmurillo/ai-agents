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

Set 9 replaces set 8 after the fixes from the bot reviews of pull request
8376. See `gate-latency-w8-set-2.md` for the registration. Both arms used
matching edits on one 48-CPU Linux host and excluded `push-ref-policy`.
The 0.73 s probe from an earlier fixture cannot predict the time for a
push with all applicable jobs.

Arm B is `377dad4f3f` (2026-12-23), the commit that moves the fixture bases of
the set. Arm A is `f4bba9ee56` (2026-12-23), the `origin/main` commit that arm B
contains. Set 9 stands while the command in "The measured commit and later
changes" prints nothing.

Set 8 is void under the rule in the method. Four commits of 2026-12-23
changed the worker pool under `scripts/validation/` after `676452d9b4`
(2026-12-23), the commit that set 8 measured: `fdae262211`, `a4a4ab99f2`,
`532e251dc9` and `87082c2063`. In a clone that holds the commits of this
branch,
`git show 377dad4f3f:.project-toolkit/metrics/gate-latency-w8-results.md`
prints the tables of set 8 as they stood at `377dad4f3f` (2026-12-23). Four
tracked records under `gate-latency-w8/` carry set 8 or its commit in their
name on 2026-12-24: `load-record-void-676452d9b4.json`,
`pre-pr-one-process-against-workers-676452d9b4.json`,
`validation-676452d9b4.json` and `worker-pool-set8.json`.

Set 7 is void under the same rule. Commit `35c6cb33ce` (2026-12-18) and
later review fixes changed the worker pool and the gate runner under
`scripts/validation/` after `bd57d1fac5` (2026-12-17), the commit that set 7
measured.
`git show 86d7ce7238:.project-toolkit/metrics/gate-latency-w8-results.md`
prints the tables of set 7 as they stood at `86d7ce7238` (2026-12-23). Three
tracked records under `gate-latency-w8/` carry set 7 or its commit in their
name on 2026-12-24: `load-record-void-bd57d1fac5.json`,
`pre-pr-one-process-against-workers-bd57d1fac5.json` and
`selection-regression-set7.json`.

## Paired runs of the pre-push hook

Over the 20 warm Python pairs of 2026-12-23 and 2026-12-24 UTC the p95 fell
from 185.8 s for arm A (`f4bba9ee56`, 2026-12-23) to 67.5 s for arm B
(`377dad4f3f`, 2026-12-23). Arm B met the 120 s target for this
sample. The individual reports name the fixture commits. The lookup
and serial Markdown records with the suffix `-set4.json` describe
the earlier measurements.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 20 | 180.3 | 185.8 | 178.2 | 190.5 | 185.8 | 190.5 |
| `python`, warm | B, after | 20 | 20 | 65.7 | 67.5 | 64.5 | 68.4 | 67.5 | 68.4 |
| `python`, cold | A, before | 3 | 3 | 184.7 | not given | 181.2 | 187.2 | not given | 187.2 |
| `python`, cold | B, after | 3 | 3 | 69.3 | not given | 67.9 | 69.9 | not given | 69.9 |
| `markdown`, warm | A, before | 5 | 5 | 161.4 | not given | 159.5 | 174.2 | not given | 174.2 |
| `markdown`, warm | B, after | 5 | 5 | 65.8 | not given | 65.0 | 67.4 | not given | 67.4 |
| `workflows`, warm | A, before | 5 | 5 | 210.6 | not given | 207.8 | 226.5 | not given | 226.5 |
| `workflows`, warm | B, after | 5 | 5 | 94.2 | not given | 91.7 | 113.2 | not given | 113.2 |

The nearest-rank p50 is the tenth smallest of 20 values.
The nearest-rank p95 is the second largest of the 20 warm Python runs.
The smaller samples support medians and ranges only. All 66 scored runs
and six warm-ups of 2026-12-23 and 2026-12-24 UTC exited 0, with no tree
changes or discarded pairs. Combining the single-run reports changed no run
status. The instrument records CLI exclusions. The common exclusion here came
from the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

**One session, four calls of the driver.** One shell command called the
driver four times, one call per sample, each after the one before it ended.
The session ran from 23:46 UTC on 2026-12-23 to 02:22 UTC on 2026-12-24.
Seven runs of the warm Python sample started on 2026-12-23 and the other 65
runs of the set started on 2026-12-24. The samples ran in the registered
order, and the arms alternated in each sample. Each warm sample ran its own
unscored pair first. The cold sample has no unscored pair in the method.

The start rule came into use in 4 of the 72 runs, for 105 s in all:
`python-head-01` and `python-base-03` of the warm sample waited 15 s each,
and `python-base-02` and `python-base-03` of the cold sample waited 30 s and
45 s. No pair was discarded and no run exited above 0. The host is shared
with other work, and the load table below gives its state at each run.

An earlier start of the session, at 23:42 UTC on 2026-12-23, was stopped
during its first unscored run. `gate-latency-w8-set-2.md` records it. It
timed no run.

- **Worker evidence.** All 36 arm B runs of 2026-12-23 and 2026-12-24 UTC exited 0 with `workers` 8, `gates_offered` 132 and an empty `gates_run_in_caller`.
  The copy of each `worker_pool` object is in `gate-latency-w8/worker-pool-set9.json`. No arm B run fell back to the caller.
- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `377dad4f3f` (2026-12-23). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
  The `python` class started 21 jobs in each run of both arms on 2026-12-23 and 2026-12-24 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `workflow-local-run`.
  The `markdown` class started 19 jobs in each run of both arms on 2026-12-24 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`, `workflow-local-run`.
  The `workflows` class started 20 jobs in each run of both arms on 2026-12-24 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

The load record of 2026-12-23 and 2026-12-24 UTC includes both arms of each
warm-up and scored pair. The table covers scored runs. No run ended with a
one-minute load above 32.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 4.67, 8.32, 15.36 | 1, 3, 35 | 17.71 | 15 |
| `python`, warm | B, after | 20 | 2.23, 3.88, 14.77 | 1, 3, 7 | 18.67 | 15 |
| `python`, cold | A, before | 3 | 11.42, 13.48, 15.54 | 4, 10, 46 | 14.28 | 75 |
| `python`, cold | B, after | 3 | 5.85, 10.37, 14.28 | 5, 15, 22 | 19.89 | 0 |
| `markdown`, warm | A, before | 5 | 9.31, 11.11, 12.15 | 2, 2, 12 | 9.81 | 0 |
| `markdown`, warm | B, after | 5 | 3.51, 5.86, 9.81 | 1, 2, 7 | 11.40 | 0 |
| `workflows`, warm | A, before | 5 | 5.38, 8.75, 13.43 | 1, 3, 18 | 9.66 | 0 |
| `workflows`, warm | B, after | 5 | 2.80, 4.81, 9.66 | 1, 4, 8 | 13.43 | 0 |

In each scored sample the median starting load was lower for B.
Each pair ran A first. The comparison does not isolate the effect
of run order on load. The highest one-minute load at the start of a run was
15.54 on 2026-12-24, before `python-base-03` of the cold sample. The highest
at the end of a run was 19.89 on 2026-12-24, after `python-head-01` of the
cold sample. The loads of set 9 are higher than those of set 8, whose highest
was 12.52. See `gate-latency-w8/load-record.json` for all 72 runs. The record
of set 8 stays as `gate-latency-w8/load-record-void-676452d9b4.json`.

### Time limits in the measured code

Arm B at `377dad4f3f` (2026-12-23) holds these limits. The table names the source for each limit.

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

All 72 pre-PR summaries of 2026-12-23 and 2026-12-24 UTC had exit code 0 and
no blocking gate. Together they recorded 9,144 passes, 216 advisory failures
and 576 skips. Skips comprised 288 `policy.already_run`, 144
`policy.ci_owned`, 72 `pr.unresolved` and 72 `policy.exempt`. No gate
reported `lookup.failed`. In one run, the unscored `workflows-head-00` on
2026-12-24, 1 of the 26 issue lookups of `validate_active_plan_closeout`
returned no usable state, and that advisory gate counted 3 findings where the
other 71 runs counted 4. The longest `pre-pr-validation` jobs took 202.62 s in
`workflows-base-01` and 66.15 s in `workflows-head-01`.

### The measured commit and later changes

The fixture commits stayed fixed for all 72 runs of 2026-12-23 and
2026-12-24 UTC. The local `origin/main` moved five times during the set,
through fetches that the session did not make. The driver recorded the
commit of `origin/main` at the start and the end of each run. The reflog of
`refs/remotes/origin/main`, read on 2026-12-24, gives the times.

| Time (UTC) | `origin/main` moved to | Run in progress |
|---|---|---|
| 2026-12-23 23:50:55 | `c10160318a` | `python-base-01`, warm |
| 2026-12-24 00:01:27 | `b1f6a529d8` | `python-base-03`, warm |
| 2026-12-24 00:17:07 | `db9a6235fb` | `python-base-07`, warm |
| 2026-12-24 00:49:44 | `2903fc3fb1` | `python-base-15`, warm |
| 2026-12-24 00:49:46 | `233e520a0f` | `python-base-15`, warm |

Only the first unscored pair and the arm A run of pair 1 started at
`f4bba9ee56`. Each of the six fixture branches keeps `f4bba9ee56` as its merge base with
`233e520a0f`, checked on 2026-12-24, so each run compared its fixture with
the base that arm A measures. The five commits change one file under the
paths of the void rule, `scripts/metrics/sg_reference_ab.py`. Neither arm
holds that change. In each arm and class the 138 gates gave the same state
and reason in every run of the set.

The actual branch push must include all applicable jobs. A hook time
over 120 s on that push requires a new measurement of arm B under the
registered method.

Check the branch for changes to the measured paths outside merges.
Set 9 stands while this command prints nothing.

```text
git log --oneline --first-parent --no-merges 377dad4f3f..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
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
