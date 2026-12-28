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

Set 11 replaces set 10 after the fixes to the refresh timeout in the pool.
See `gate-latency-w8-set-2.md` for the registration, the stop of the session
and its two interruptions. Both arms used matching edits on one 48-CPU Linux
host and excluded `push-ref-policy`. The 0.73 s probe from an earlier fixture
cannot predict the time for a push with all applicable jobs.

Arm B is `eaebb3abf6` (2026-12-24), the last commit before the one that registers the
set. Arm A is `1ccf63a751` (2026-12-24), the `origin/main` commit that arm B contains.
Set 11 stands while the command in "The measured commit and later changes"
prints nothing.

Set 10 is void under the rule in the method. Four commits of 2026-12-24 changed
files under `scripts/validation/` after `ce39d5d9ea` (2026-12-24), the commit that
set 10 measured: `3ad671e060`, `0f0c5758a6`, `c2726cf9d0` and `f13fea5cdb`.
In a clone that holds the commits of this branch,
`git show eaebb3abf6:.project-toolkit/metrics/gate-latency-w8-results.md`
prints the tables of set 10 as they stood at `eaebb3abf6` (2026-12-24). The records of
the void sets stay under `gate-latency-w8/`. Each carries the number of its
set or its commit in its name, and `gate-latency-w8-set-2.md` says why each
set ended.

## Paired runs of the pre-push hook

Arm B met the 120 s target for the warm Python sample. Its p95 is 80.4 s
over the 20 kept pairs of 2026-12-24 and 2026-12-25 UTC and 81.2 s with the 4
discarded pairs put back. The method reads the target against the larger of
the two. The slowest arm B run of that sample took 146.0 s, in a discarded
pair, so a push on a loaded host can take more than 120 s.

Arm A (`1ccf63a751`, 2026-12-24) has a p95 of 216.1 s over all 24 scored runs. It has no
p95 over the kept pairs: one of those 20 runs did not exit 0, and 19 complete
runs are fewer than the 20 the method needs. The individual reports name the
fixture commits. The lookup and serial Markdown records with the suffix
`-set4.json` describe the earlier measurements.

| Sample | Arm | Scored runs | Kept, complete | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 24 | 19 | 192.1 | not given | 183.4 | 216.1 | 216.1 | 219.0 |
| `python`, warm | B, after | 24 | 20 | 73.4 | 80.4 | 69.5 | 80.6 | 81.2 | 146.0 |
| `python`, cold | A, before | 3 | 3 | 193.4 | not given | 192.8 | 194.1 | not given | 194.1 |
| `python`, cold | B, after | 3 | 3 | 72.9 | not given | 71.8 | 77.7 | not given | 77.7 |
| `markdown`, warm | A, before | 5 | 5 | 167.2 | not given | 162.6 | 174.5 | not given | 174.5 |
| `markdown`, warm | B, after | 5 | 5 | 68.9 | not given | 68.8 | 88.5 | not given | 88.5 |
| `workflows`, warm | A, before | 11 | 5 | 228.9 | not given | 224.5 | 265.7 | not given | 265.7 |
| `workflows`, warm | B, after | 11 | 5 | 95.1 | not given | 92.4 | 99.3 | not given | 137.4 |

"Scored runs" counts the kept and the discarded pairs. "Kept, complete"
counts the kept runs that exited 0, and the columns from p50 to Max read
those. The every-run columns read every scored run, complete or not. The
nearest-rank p95 is the second largest of the 20 kept warm Python runs of
arm B, and the twenty-third smallest of the 24 scored runs. The smaller
samples support medians and ranges only. Combining the single-run reports
changed no run status. The instrument records CLI exclusions. The common
exclusion here came from the environment variable `LEFTHOOK_EXCLUDE`, as the
method specifies.

**One arm A run that failed.** The arm A run of pair 1 of the warm Python
sample exited 1 after 190.5 s on 2026-12-24. The gate `Security Suppressions Diff`
failed in `pre-pr-validation`. The shared clone was shallow at the end of
that run and of no other run of the set. That gate needs complete Git history
and failed in the same state in set 10. The process that made the clone
shallow was not looked for in this set. The method keeps such a run in the
every-run figures and out of the complete-run figures.

**One stop of the session, cause not found.** At 02:49 UTC on 2026-12-25 the
arm B run of pair 1 of the warm `workflows` sample exited 1 after 91.1 s. The
job `workflow-local-run` failed after 1.39 s, and every other job passed. The
instrument does not save hook output, so the error text is lost. More than
1,700 repeats of that job on 2026-12-25 all exited 0, alone, beside a whole hook
and beside a pre-PR run with 8 workers. This failure is unexplained, and it is
not shown to come from outside the branch. It did not occur again in the 15
arm B runs that followed. Neither run of the pair enters any figure (arm A
took 208.5 s). The sample started again whole: pair 2 is its unscored pair,
and pairs 6, 7, 11, 12 and 13 are its 5 kept pairs.

**Ten discarded pairs.** The load rule discarded 4 warm Python pairs and 6
warm `workflows` pairs. In each, at least one run ended with a 1-minute load
above 32.0. All 20 runs exited 0. The replacement pairs ran at the end of
their own sample. The method says "at the end of the session", so this is a
departure from it.

| Pair | A wall clock (s) | A load at end | B wall clock (s) | B load at end |
|---|---|---|---|---|
| `python` 7 | 189.7 | 16.38 | 146.0 | 63.10 |
| `python` 18 | 214.0 | 41.20 | 74.4 | 19.47 |
| `python` 20 | 215.2 | 47.78 | 78.5 | 24.88 |
| `python` 21 | 219.0 | 59.06 | 81.2 | 27.01 |
| `workflows` 3 | 220.0 | 36.15 | 94.7 | 11.84 |
| `workflows` 4 | 217.5 | 41.23 | 100.3 | 23.06 |
| `workflows` 5 | 248.6 | 61.93 | 97.2 | 19.82 |
| `workflows` 8 | 227.3 | 19.62 | 114.3 | 38.31 |
| `workflows` 9 | 257.2 | 51.66 | 137.4 | 38.77 |
| `workflows` 10 | 241.4 | 47.41 | 122.4 | 48.21 |

**One session, four starts.** The session ran from 21:13 UTC on 2026-12-24 to
23:36 UTC on 2026-12-25.

| Start (UTC) | End | Reason for the end |
|---|---|---|
| 2026-12-24 21:13 | 2026-12-25 between 01:11 and 01:14 | The agent run that started the session failed. Pairs 1 to 19 of the warm Python sample were complete |
| 2026-12-25 01:15 | 2026-12-25 02:49 | The failed arm B run above |
| 2026-12-25 15:34 | 2026-12-25 23:02 | The user service manager of the host stopped the service. The arm A run of cold pair 3 was in progress and left no record |
| 2026-12-25 23:27 | 2026-12-25 23:36 | The session was complete |

The gap between pairs 19 and 20 of the warm Python sample comes from the
first row. The driver kept each recorded run and repeated none. The samples
ran in the registered order and the arms alternated in each sample. Each warm
sample ran its own unscored pair first. The cold sample has no unscored pair
in the method.

- **Worker evidence.** All 48 arm B runs of 2026-12-24 and 2026-12-25 UTC had `workers` 8, `gates_offered` 132 and an empty `gates_run_in_caller`, the failed run included.
  The copy of each `worker_pool` object is in `gate-latency-w8/worker-pool-set11.json`. No arm B run fell back to the caller.
- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `eaebb3abf6` (2026-12-24). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
  The `python` class started 21 jobs in both arms on 2026-12-24 and 2026-12-25 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `workflow-local-run`.
  The `markdown` class started 19 jobs. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`, `workflow-local-run`.
  The `workflows` class started 20 jobs. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

The load record of 2026-12-24 and 2026-12-25 UTC includes both arms of every pair: the
unscored pairs, the kept pairs, the discarded pairs and the pair at which the
session stopped. The table covers the kept and the discarded runs.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 24 | 8.64, 14.95, 16.00 | 1, 5.5, 19 | 59.06 | 6060.5 |
| `python`, warm | B, after | 24 | 4.17, 14.48, 15.94 | 3, 8, 28 | 63.10 | 4320.3 |
| `python`, cold | A, before | 3 | 13.94, 14.77, 15.65 | 4, 9, 17 | 21.00 | 615 |
| `python`, cold | B, after | 3 | 8.75, 11.65, 14.54 | 5, 6, 7 | 21.82 | 45 |
| `markdown`, warm | A, before | 5 | 5.45, 9.30, 14.99 | 1, 2, 6 | 14.91 | 465 |
| `markdown`, warm | B, after | 5 | 2.44, 3.92, 14.91 | 1, 2, 20 | 31.88 | 0 |
| `workflows`, warm | A, before | 11 | 9.99, 15.13, 15.94 | 3, 8, 23 | 61.93 | 2985 |
| `workflows`, warm | B, after | 11 | 14.37, 15.04, 15.92 | 1, 7, 16 | 48.21 | 17821.6 |

The host carried other work during the whole session. Part of it belonged to
the release plan that holds this workstream: evaluation passes, pre-PR runs,
full test suites, reviews and pushes of other branches. The rest belonged to
other sessions. Loads up to 122.64 were read while the session waited.

The median starting load was lower for B in each sample, and each pair ran A
first. The comparison does not isolate the effect of run order on load. The
highest one-minute load at the start of a run was 16.00 on 2026-12-25, before
`python-base-19` of the warm sample. The highest at the end of a run was
63.10 on 2026-12-24, after `python-head-07` of the warm sample, a discarded run.
The highest of set 10 was 43.65. See `gate-latency-w8/load-record.json` for
all 96 runs. The record of set 10 stays as
`gate-latency-w8/load-record-void-ce39d5d9ea.json`.

Of the 96 runs of 2026-12-24 and 2026-12-25 UTC, 55 waited for the start rule, for
33,182.4 s in all. A wait reached its 1800 s limit 11 times. The session
recorded each and waited again, as the registration of set 11 allows.

| Run that waited | Times the limit was reached | Seconds waited in all |
|---|---|---|
| `python-base-03`, warm | 1 | 1,935.2 |
| `python-head-03`, warm | 1 | 2,370.2 |
| `python-base-08`, warm | 1 | 2,475.3 |
| `workflows-head-03`, warm | 1 | 2,520.4 |
| `workflows-head-04`, warm | 4 | 7,920.8 |
| `workflows-head-05`, warm | 2 | 4,545.3 |
| `workflows-head-09`, warm | 1 | 1,905.1 |

### Time limits in the measured code

Arm B at `eaebb3abf6` (2026-12-24) holds these limits. The table names the source for each limit.

| Limit | Source | Value |
|---|---|---|
| One submission | `scripts/validation/pre_pr_pool_deadline.py`, `START_SECONDS` | 30.0 s |
| Shared deadline for startup, waits and shutdown | `scripts/validation/pre_pr_pool_deadline.py`, `POOL_SECONDS` | 210.0 s |
| Output of one gate stream that a worker returns in memory | `scripts/validation/pre_pr_pool_worker.py`, `STREAM_LIMIT` | 65,536 characters |
| Time a stopping worker gets before the hard exit | `scripts/validation/pre_pr_pool_stop.py`, `STOP_GRACE_SECONDS` | 10.0 s |
| One issue lookup | `scripts/validation/active_plan_closeout.py`, `GH_TIMEOUT_SECONDS` | 30 s |
| Affected-test selection | `scripts/validation/git_hook_policy.py`, `ON_DEMAND_SELECTION_TIMEOUT_SECONDS` | 180 s |
| The `pre-pr-validation` job | `lefthook.yml`, `timeout` | 9m |

ADR-134 (`.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`)
records how the pool behaves at these limits.
Of the 96 pre-PR summaries of 2026-12-24 and 2026-12-25 UTC, 95 had exit code 0 and no
blocking gate. Together those 95 recorded 12,160 passes, 190 advisory failures
and 760 skips. Skips comprised 380 `policy.already_run`, 190
`policy.ci_owned`, 95 `pr.unresolved` and 95 `policy.exempt`. No gate reported
`lookup.failed`. The other summary is the one of `python-base-01`. In each arm
and class the 138 gates gave the same state and reason in all of those 95
summaries. The longest `pre-pr-validation` jobs took 240.59 s in
`workflows-base-13` and 92.52 s in `python-head-07`.

### The measured commit and later changes

The fixture commits stayed fixed for all 96 runs of 2026-12-24 and 2026-12-25 UTC. The
local `origin/main` moved 35 times between the first start and the end of the
session, from `7fd225b492` (2026-12-24) to `d2b3e8151d` (2026-12-25): 34 fetches and
one move that a pytest guard recorded. The reflog of
`refs/remotes/origin/main` gives each move with its time. The driver recorded
the commit of `origin/main` at the start and the end of each run, and it
changed during 3 runs.

No run started at `1ccf63a751`. Each of the six fixture branches keeps `1ccf63a751` as its
merge base with `d2b3e8151d` (2026-12-25), so each run compared its fixture with
the base that arm A measures. In the range `1ccf63a751..d2b3e8151d` six commits
change files under the paths of the void rule: `262689f336`, `e5c80c3944`,
`770a194f63`, `342ed3e9d7` and `73fb79823f` of 2026-12-24, and `026d9f4bd5` of
2026-12-25. Neither arm holds those changes.

**The merge of `origin/main` after the measured commit.** The merge commit
`4ff50caabd` (2026-12-26 UTC) brought the range `1ccf63a751..02fa0f5af1`
(2026-12-26 UTC) into the branch. By the method, a merge does not void the
set, and no timing here describes the merged tree. Nine commits of the range
change files on the list of the void rule: the six above, and `bceb618f66`,
`5304b43b0b` and `02fa0f5af1` of 2026-12-26 UTC. They changed these 18 files:

- `lefthook.yml`, `pyproject.toml` and `uv.lock`
- in `scripts/validation/`: `adr_lifecycle_baseline.json`,
  `check_agent_skill_discriminator.py`, `check_capability_graph.py`,
  `check_citation_freshness.py`, `check_push_lock_before_commit.py`,
  `check_skill_raw_gh.py`, `checks_tooling.py`, `citation_reverse_pass.py`,
  `citation_scope.py`, `git_hook_policy.py`, `pre_pr.py`,
  `pre_pr_reexports.py`, `pre_pr_sequence.py`,
  `skill_portability_baseline.json` and `vendor_portability_baseline.txt`

The range removed the gate `Planning Artifacts`, its pre-push job
`planning-artifacts` and the pre-commit job `planning-advisory`, and it added
the gate `Skill Raw gh Instructions`. So the merged tree of 2026-12-26 still
has 138 gates, and its pre-push hook has 24 named jobs where the measured hook
had 25.

The actual branch push must include all applicable jobs. A hook time
over 120 s on that push requires a new measurement of arm B under the
registered method.

Check the branch for changes to the measured paths outside merges.
Set 11 stands while this command prints nothing.

```text
git log --oneline --first-parent --no-merges eaebb3abf6..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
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
