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

Set 10 replaces set 9 after the fixes to the stop of the worker pool. See
`gate-latency-w8-set-2.md` for the registration and for the two stops of
the session. Both arms used matching edits on one 48-CPU Linux host and
excluded `push-ref-policy`. The 0.73 s probe from an earlier fixture cannot
predict the time for a push with all applicable jobs.

Arm B is `ce39d5d9ea` (2026-12-24), the commit that registers the set. Arm A is `ebaf4a80d7`
(2026-12-24), the `origin/main` commit that arm B contains. Set 10 stands while
the command in "The measured commit and later changes" prints nothing.

Set 9 is void under the rule in the method. Six commits of 2026-12-24 changed
files under `scripts/validation/` after `377dad4f3f` (2026-12-23), the
commit that set 9 measured: `6dad185a0c`, `269793b12d`, `87560923bb`,
`f94adcd8f1`, `da3920c059` and `379e69fab6`. In a clone that holds the
commits of this branch,
`git show ce39d5d9ea:.project-toolkit/metrics/gate-latency-w8-results.md`
prints the tables of set 9 as they stood at `ce39d5d9ea` (2026-12-24). Four tracked
records under `gate-latency-w8/` carry set 9 or its commit in their name on
2026-12-24: `load-record-void-377dad4f3f.json`,
`pre-pr-one-process-against-workers-377dad4f3f.json`,
`validation-377dad4f3f.json` and `worker-pool-set9.json`.

Sets 7 and 8 are void under the same rule. Their records keep the names
that carry `bd57d1fac5` (2026-12-17) and `676452d9b4` (2026-12-23) or the
number of the set, and `gate-latency-w8-set-2.md` says why each set ended.

## Paired runs of the pre-push hook

Over the 20 kept warm Python pairs of 2026-12-24 UTC the p95 fell from 198.7 s
for arm A (`ebaf4a80d7`, 2026-12-24) to 76.9 s for arm B (`ce39d5d9ea`, 2026-12-24). With the 3
discarded pairs put back, the arm B p95 is 92.6 s. The method reads the
120 s target against the larger of the two arm B figures, and arm B met it
for this sample. The individual reports name the fixture commits. The
lookup and serial Markdown records with the suffix `-set4.json` describe
the earlier measurements.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 23 | 20 | 188.4 | 198.7 | 183.0 | 212.9 | 207.5 | 212.9 |
| `python`, warm | B, after | 23 | 20 | 70.7 | 76.9 | 68.9 | 77.1 | 92.6 | 102.6 |
| `python`, cold | A, before | 3 | 3 | 193.2 | not given | 184.8 | 205.0 | not given | 205.0 |
| `python`, cold | B, after | 3 | 3 | 71.7 | not given | 69.7 | 77.6 | not given | 77.6 |
| `markdown`, warm | A, before | 5 | 5 | 171.8 | not given | 166.5 | 193.4 | not given | 193.4 |
| `markdown`, warm | B, after | 5 | 5 | 74.2 | not given | 72.5 | 88.5 | not given | 88.5 |
| `workflows`, warm | A, before | 7 | 5 | 211.0 | not given | 208.3 | 216.5 | not given | 216.5 |
| `workflows`, warm | B, after | 7 | 5 | 94.1 | not given | 92.3 | 100.1 | not given | 100.1 |

"Scored runs" counts every run outside the unscored pairs. The nearest-rank
p50 is the tenth smallest of 20 values. The nearest-rank p95 is the second
largest of the 20 kept warm Python runs, and the twenty-second smallest of
the 23 runs of the every-run figure. The smaller samples support medians
and ranges only. Combining the single-run reports changed no run status.
The instrument records CLI exclusions. The common exclusion here came from
the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

**Three discarded pairs.** Pairs 19, 21 and 22 of the warm Python sample
were discarded by the load rule, and pairs 21, 22 and 23 replaced them. The
replacement pairs ran at the end of that sample, before the other samples.
The method says "at the end of the session". In
each of the three the arm B run ended with a 1-minute load above 32.0:
43.65, 35.22 and 36.36. The arm B runs of those pairs took 92.6 s, 102.6 s
and 79.9 s, and the arm A runs 194.2 s, 207.5 s and 195.4 s. All six runs
exited 0. The host carried other work during the session, and the load
table below gives its state.

**Two stops of the session.** Both are recorded in
`gate-latency-w8-set-2.md`, each before the next run started. In both, the
shared clone was shallow and a check that needs complete Git history failed.
That file infers the cause of both and saw neither fetch: a session in
another worktree runs a script that fetches with a depth limit. It ran that
script 5 minutes after the first stop, and it started a command 2 s before
the time on the `.git/shallow` file of the second stop. The method says that
an arm B run that does not exit 0 stops the session. The session started
again after each stop, under a note in that file written before the next run.

| Stop (UTC) | Pair | Arm A run | Arm B run | What failed |
|---|---|---|---|---|
| 2026-12-24 13:31 | `workflows` 1, warm | exit 1, 0.9 s | exit 1, 0.9 s | The job `security-suppression-policy`, before `pre-pr-validation` started |
| 2026-12-24 14:00 | `workflows` 5, warm | exit 0, 212.8 s | exit 1, 93.4 s | The gate `Security Suppressions Diff` in `pre-pr-validation`, after the clone became shallow during the run |

Neither pair enters any figure of either arm. After the first stop the
warm `workflows` sample started again whole: pair 2 is its unscored pair
and pairs 3, 4, 6, 7 and 8 are its 5 scored pairs. From the first stop on,
a run started only in a clone with complete history. No run waited for
that rule, and `workflows-head-05` is the one run that ended in a shallow
clone. Both facts come from the driver records of the session, which are
not tracked; the load record has no column for them. The cause lies outside this branch: a search of `lefthook.yml` and
`scripts/validation/` at `ce39d5d9ea` (2026-12-24) finds no fetch with a depth limit
that the hook runs.

**One session, three starts.** The session ran from 10:31 UTC to 14:34 UTC
on 2026-12-24: the first start to 13:31 UTC, the second from 13:37 UTC to
14:00 UTC, the third from 14:03 UTC. The first run started at 10:51 UTC,
after a wait for the start rule. The samples ran in the registered order,
and the arms alternated in each sample. Each warm sample ran its own
unscored pair first. The cold sample has no unscored pair in the method.

The start rule came into use in 29 of the 84 runs, for 2,805 s in all. The
load record gives the wait of each run.

- **Worker evidence.** All 40 arm B runs of 2026-12-24 UTC that exited 0 had `workers` 8, `gates_offered` 132 and an empty `gates_run_in_caller`.
  The arm B run that failed in `pre-pr-validation` held the same three values. The copy of each `worker_pool` object is in
  `gate-latency-w8/worker-pool-set10.json`, that run included. The arm B run of pair 1 ended before the job and wrote no summary. No arm B run fell back to the caller.
- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `ce39d5d9ea` (2026-12-24). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
  The `python` class started 21 jobs in each run of both arms that exited 0 on 2026-12-24 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `workflow-local-run`.
  The `markdown` class started 19 jobs in each such run. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`, `workflow-local-run`.
  The `workflows` class started 20 jobs in each such run. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

The load record of 2026-12-24 UTC includes both arms of every pair: the unscored
pairs, the kept pairs, the discarded pairs and the two pairs at which the
session stopped. The table covers the kept and the discarded runs, and for
the warm `workflows` sample also the 2 runs per arm of the stopped pairs.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 23 | 7.55, 14.36, 15.97 | 2, 5, 15 | 28.30 | 660 |
| `python`, warm | B, after | 23 | 3.36, 12.42, 15.97 | 2, 6, 34 | 43.65 | 360 |
| `python`, cold | A, before | 3 | 6.99, 13.17, 14.80 | 4, 4, 10 | 27.06 | 75 |
| `python`, cold | B, after | 3 | 5.82, 7.34, 13.32 | 6, 7, 10 | 20.96 | 75 |
| `markdown`, warm | A, before | 5 | 8.49, 15.70, 15.88 | 3, 5, 13 | 28.75 | 135 |
| `markdown`, warm | B, after | 5 | 7.08, 12.83, 14.60 | 5, 9, 15 | 22.90 | 210 |
| `workflows`, warm | A, before | 7 | 2.19, 9.23, 15.88 | 1, 5, 11 | 13.48 | 60 |
| `workflows`, warm | B, after | 7 | 2.99, 9.23, 13.48 | 2, 6, 19 | 19.73 | 0 |

Over the kept and the discarded runs the median starting load was lower for
B in each sample. For the warm `workflows` sample that median is
6.79 for A and 6.22 for B over 5 runs each, and the
table row, which adds the stopped pairs, gives 9.23 for both.
Each pair ran A first. The comparison does not isolate the effect
of run order on load. The highest one-minute load at the start of a run was
15.97 on 2026-12-24, before `python-base-01` of the warm sample. The highest at
the end of a run was 43.65 on 2026-12-24, after `python-head-19` of the warm
sample, a discarded run. The loads of set 10 are higher than those of set 9,
whose highest was 19.89. See `gate-latency-w8/load-record.json` for all 84
runs. The record of set 9 stays as
`gate-latency-w8/load-record-void-377dad4f3f.json`.

### Time limits in the measured code

Arm B at `ce39d5d9ea` (2026-12-24) holds these limits. The table names the source for each limit.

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

Of the 82 pre-PR summaries of 2026-12-24 UTC, 81 had exit code 0 and no blocking
gate. Together those 81 recorded 10,287 passes, 243 advisory failures and
648 skips. Skips comprised 324 `policy.already_run`, 162 `policy.ci_owned`,
81 `pr.unresolved` and 81 `policy.exempt`. No gate reported
`lookup.failed`. The other summary is the one of `workflows-head-05`. The
two runs of pair 1 of the warm `workflows` sample wrote no summary. In each
arm and class the 138 gates gave the same state and reason in every run
that exited 0. The longest `pre-pr-validation` jobs took 199.52 s in
`workflows-base-02` and 65.04 s in `workflows-head-08`.

### The measured commit and later changes

The fixture commits stayed fixed for all 84 runs of 2026-12-24 UTC. The local
`origin/main` moved 20 times between the first start and the end of the
session, from `bd693088fc` to `408fc3c7ef` (both 2026-12-24): 19 fetches and one
fast-forward that a pytest guard recorded. The driver of the session runs no
command that moves that ref. The reflog of `refs/remotes/origin/main`,
read on 2026-12-24, gives each move with its time. The driver recorded the
commit of `origin/main` at the start and the end of each run, and it changed
during 11 runs.

No run started at `ebaf4a80d7`. Each of the six fixture branches keeps `ebaf4a80d7` as its
merge base with `408fc3c7ef`, checked on 2026-12-24, so each run compared its
fixture with the base that arm A measures. In the range `ebaf4a80d7..408fc3c7ef`
six commits of 2026-12-24 change files under the paths of the void rule:
`bd7e536aee`, `a46e57e65b`, `0f4ed420ac`, `9612cb263a`, `f642ebf660` and
`1e51b5ec4b`. Neither arm holds those changes.

The actual branch push must include all applicable jobs. A hook time
over 120 s on that push requires a new measurement of arm B under the
registered method.

Check the branch for changes to the measured paths outside merges.
Set 10 stands while this command prints nothing.

```text
git log --oneline --first-parent --no-merges ce39d5d9ea..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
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
