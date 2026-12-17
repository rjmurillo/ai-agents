---
type: metrics
id: gate-latency-w8-results
title: Results of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Results of the paired pre-push latency runs for workstream W8

The method is in `gate-latency-w8.md`. It was committed before any scored run.

## Scope of the measurements

Set 4 replaces the earlier runs after changes to worker timeouts,
output limits and fetch diagnostics. Each arm used the same fixtures on
one 48-CPU Linux host. Both arms excluded `push-ref-policy`. The 0.73 s
probe in the method cannot predict the elapsed time of a full push.

## Paired runs of the pre-push hook

On 2026-12-17 the warm Python p95 over 20 pairs fell from 172.9 s
for arm A (`cff9edab67`, 2026-12-17) to 60.1 s for arm B (`0f61ca1104`, 2026-12-17). Arm B
met the 120 s target. The fixture commits appear in the individual
reports. See `gate-latency-w8-set-2.md` for the replacement rules.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 20 | 167.4 | 172.9 | 163.4 | 181.1 | 172.9 | 181.1 |
| `python`, warm | B, after | 20 | 20 | 55.7 | 60.1 | 54.8 | 61.0 | 60.1 | 61.0 |
| `python`, cold | A, before | 3 | 3 | 164.1 | not given | 163.6 | 164.3 | not given | 164.3 |
| `python`, cold | B, after | 3 | 3 | 54.8 | not given | 54.7 | 56.3 | not given | 56.3 |
| `markdown`, warm | A, before | 5 | 5 | 367.6 | not given | 367.2 | 369.2 | not given | 369.2 |
| `markdown`, warm | B, after | 5 | 5 | 152.0 | not given | 151.8 | 154.5 | not given | 154.5 |
| `workflows`, warm | A, before | 5 | 5 | 282.8 | not given | 192.9 | 417.3 | not given | 417.3 |
| `workflows`, warm | B, after | 5 | 5 | 82.5 | not given | 81.7 | 154.3 | not given | 154.3 |

The nearest-rank p50 is the tenth smallest of 20 values.
The nearest-rank p95 is the second largest of the 20 warm Python runs.
The smaller samples support medians and ranges only. All 66 scored runs
and six warm-ups on 2026-12-17 exited 0, with no tree changes or discarded
pairs. Combining the single-run reports changed no run status. The
instrument records CLI exclusions. The common exclusion here came from
the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `0f61ca1104` (2026-12-17). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
  The `python` class started 21 jobs in each run of both arms on 2026-12-17. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `workflow-local-run`.
  The `markdown` class started 19 jobs in each run of both arms on 2026-12-17. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`, `workflow-local-run`.
  The `workflows` class started 20 jobs in each run of both arms on 2026-12-17. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

The 2026-12-17 load record includes both arms of each warm-up and scored
pair. The table covers scored runs. No run ended with a one-minute load above 32.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 3.42, 8.50, 15.79 | 1, 5, 22 | 26.59 | 60 |
| `python`, warm | B, after | 20 | 1.44, 6.84, 15.15 | 1, 5, 13 | 19.85 | 45 |
| `python`, cold | A, before | 3 | 3.24, 7.10, 8.49 | 1, 2, 3 | 3.58 | 0 |
| `python`, cold | B, after | 3 | 1.91, 3.01, 3.58 | 1, 2, 12 | 8.49 | 0 |
| `markdown`, warm | A, before | 5 | 0.83, 1.05, 7.81 | 1, 1, 3 | 1.02 | 0 |
| `markdown`, warm | B, after | 5 | 0.29, 0.55, 1.02 | 1, 1, 5 | 1.37 | 0 |
| `workflows`, warm | A, before | 5 | 1.32, 3.05, 7.94 | 1, 2, 4 | 3.59 | 0 |
| `workflows`, warm | B, after | 5 | 1.38, 1.60, 2.30 | 1, 2, 2 | 7.94 | 0 |

### Failed issue lookups

The advisory gate `validate_active_plan_closeout` asks GitHub for the state of the tracking issues of the active plans.
When a lookup gives no state, the gate result is `BLOCKED` with the reason `lookup.failed`.
The policy treats this result as advisory. All 72 runs on 2026-12-17 held the same policy text.
`scripts/validation/active_plan_closeout.py` is the same file in both arms.

| Sample | Arm | Kept runs | Runs with failed lookups | Gate time on failure (s), min to max | `bot-cascade-advisory` (s), min, median, max |
|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 0 | none failed | 0.6, 0.7, 1.1 |
| `python`, warm | B, after | 20 | 0 | none failed | 0.6, 0.7, 1.4 |
| `python`, cold | A, before | 3 | 0 | none failed | 0.6, 0.6, 0.7 |
| `python`, cold | B, after | 3 | 0 | none failed | 0.7, 0.7, 0.7 |
| `markdown`, warm | A, before | 5 | 5 | 90.0 to 90.1 | 90.2, 90.2, 90.3 |
| `markdown`, warm | B, after | 5 | 5 | 90.0 to 90.1 | 90.2, 90.2, 90.3 |
| `workflows`, warm | A, before | 5 | 3 | 90.0 to 90.1 | 0.6, 0.9, 90.3 |
| `workflows`, warm | B, after | 5 | 2 | 90.1 | 0.6, 1.0, 90.3 |

The load rule discarded no pair. The failed lookups remain in all timing
figures. They affected all ten scored Markdown runs and both Markdown
warm-ups. Arm B had a Markdown median of 152.0 s on 2026-12-17.
This sample cannot establish Markdown performance with working lookups.

The affected gate reported `18 of 18 issue lookup(s) returned no usable state`.
It ran for 90.0 to 90.1 s on each affected run. At `0f61ca1104` (2026-12-17)
the gate allows eight concurrent lookups with a 30 s timeout each.
Three batches reaching that limit would explain the timing. The records
do not contain the lookup process output or establish a cause.

For the gate times and reasons, see `gate-latency-w8/active-plan-lookups-set4.json`.
The hook overlaps jobs, and arm B overlaps gates. Subtracting either
advisory duration would give an unsupported estimate.

### Other delays in the serial Markdown runs

On 2026-12-17 the sum of the other 136 gate times in arm A went from
124.9 s in the warm-up to 257.7 to 259.4 s in the five scored runs.
For each gate, compare the median of the five runs with the warm-up.
Of the 136 gates, 26 took at least one second longer. The largest
increase was 10.02 s for `validate_workflow_yaml`. The other 25
increases in this group ranged from 4.34 to 5.01 s.

The base-ref probe in `scripts/validation/checks_common.py` has a
five-second timeout. It does not cache transient failures. The gate
records do not identify the calls that took the extra time.
See `gate-latency-w8/markdown-serial-gates-set4.json` for all 136 rows.

### Time limits in the measured code

Arm B at `0f61ca1104` (2026-12-17) holds these limits. The table names the source for each limit.

| Limit | Source | Value |
|---|---|---|
| All gate workers of one `pre_pr.py` run | `scripts/validation/pre_pr_pool.py`, `POOL_SECONDS` | 210.0 s |
| Output of one gate stream that a worker returns in memory | `scripts/validation/pre_pr_pool_worker.py`, `STREAM_LIMIT` | 65,536 characters |
| Time a stopping worker gets before the hard exit | `scripts/validation/pre_pr_pool_worker.py`, `STOP_GRACE_SECONDS` | 10.0 s |
| One issue lookup | `scripts/validation/active_plan_closeout.py`, `GH_TIMEOUT_SECONDS` | 30 s |
| Affected-test selection | `scripts/validation/git_hook_policy.py`, `PRE_PUSH_SELECTION_TIMEOUT_SECONDS` | 180 s |
| The `pre-pr-validation` job | `lefthook.yml`, `timeout` | 9m |

A gate whose output passes the stream limit returns it as a file. A gate whose worker gives no result runs again in the main process.
A wait that passes the pool limit raises an error, and the gate does not start again.

- **No hook or worker pool reported a fatal timeout.** All 72 hook runs on 2026-12-17 exited 0. Each `pre_pr.py` summary has exit code 0 and no blocking gate.
- **Gate results in those runs.** 9072 `PASS`, 288 `SKIP` with `policy.already_run`, 197 `FAIL` with `advisory.findings`, 144 `SKIP` with `policy.ci_owned`, 72 `SKIP` with `pr.unresolved`, 72 `SKIP` with `policy.exempt`, 19 `BLOCKED` with `lookup.failed` (2026-12-17).
- **Longest `pre-pr-validation` job of arm B.** 128.2 s in `workflows-head-00` on 2026-12-17. The pool limit is 210.0 s.
- **Longest `pre-pr-validation` job of arm A.** 394.8 s in `workflows-base-01` on 2026-12-17. The job limit is 9m.

### The measured commit and later changes

On 2026-12-17 the remote base advanced from `cff9edab67` to `680237fcaa`.
The fixture commits stayed fixed. The following files changed in that
range on the method's list.

- `scripts/validation/check_host_tier_matrix.py`
- `scripts/validation/host_tier_matrix_expressions.py`
- `scripts/validation/host_tier_matrix_legs.py`
- `scripts/validation/host_tier_matrix_result.py`
- `scripts/validation/host_tier_matrix_trust.py`

The same range updated host tests and added evaluation cases. The push
must use the merged tree with all applicable jobs enabled. A push over 120 s
requires a new measurement of arm B under the registered method.

Check the branch for changes to the measured paths outside merges.

```text
git log --oneline --first-parent --no-merges 0f61ca1104..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

### Interruptions during the workflow sample

Two server restarts interrupted collection on 2026-12-17. Pair 2 ended at
12:45:22 UTC. Collection resumed with arm A of pair 3 at 15:08:12 UTC.
That run ended at 15:12:56 UTC. Collection resumed again with arm B
of pair 3 at 15:25:53 UTC. Neither interruption left a report for
the next run. The same host and fixture commits were used throughout.
The 66 saved driver records at the first restart and the 67 at the
second matched their checksums at the end.

The workflow sample spans three sessions and departs from the
single-session method. Pair 3 crosses a session boundary. Lookup results
and advisory times can differ between the arms. Treat these workflow
times as observations only. The 20 warm Python pairs used for the target,
the cold Python sample and the Markdown sample finished in the first session.

The gate reported `BLOCKED` for `lookup.failed` and `FAIL` for
`advisory.findings`. Both results were advisory under the same policy.
Pair 3 had a failed lookup only in arm A. Its timing difference cannot
be attributed to worker concurrency alone.

| Workflow pair | Arm | Start UTC | Hook (s) | Active plan lookup gate | Bot advisory job (s) |
|---|---|---|---|---|---|
| Warm-up | A | 12:16:50 | 414.5 | BLOCKED | 90.29 |
| Warm-up | B | 12:23:45 | 154.2 | BLOCKED | 90.22 |
| 1 | A | 12:26:20 | 417.3 | BLOCKED | 90.27 |
| 1 | B | 12:33:18 | 154.3 | BLOCKED | 90.22 |
| 2 | A | 12:35:53 | 414.5 | BLOCKED | 90.24 |
| 2 | B | 12:42:47 | 153.9 | BLOCKED | 90.29 |
| 3 | A | 15:08:12 | 282.8 | BLOCKED | 0.77 |
| 3 | B | 15:25:53 | 81.9 | FAIL | 0.61 |
| 4 | A | 15:27:15 | 192.9 | FAIL | 0.63 |
| 4 | B | 15:30:29 | 81.7 | FAIL | 0.65 |
| 5 | A | 15:31:51 | 193.8 | FAIL | 0.92 |
| 5 | B | 15:35:05 | 82.5 | FAIL | 1.03 |

### Two other departures from the method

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

## Affected-test selection on the regression sample

On 2026-12-17, the local selection command caught all six regressions at
`0f61ca1104`, the commit for arm B. Of the 26 listed tests, 23 failed only
after a reversal. One also failed in the control and two did not run.
The sample consists of six handpicked fixes. It cannot estimate the miss
rate on other changes.

Each run started from the same local SQLite backup. The control used
the clean tree. For each item, the driver reversed only the fix on the
listed source path, ran the command below, restored the file and checked
the tree. The command had no test path filters.

```text
uv run python scripts/validation/git_hook_policy.py pytest
```

A catch requires a listed test to fail after reversal and its full test
name to be absent from the control log. All 26 tests passed when run
directly on the clean tree. No selection run reached the time limit.

| Item | Listed | Failed only after reversal | Also failed in control | Unselected | Tests selected | Seconds |
|---|---|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 | 5976 | 46.6 |
| S2 | 5 | 5 | 0 | 0 | 5833 | 48.6 |
| S3 | 4 | 4 | 0 | 0 | 5854 | 59.9 |
| S4 | 2 | 1 | 1 | 0 | 5786 | 58.5 |
| S5 | 5 | 5 | 0 | 0 | 5900 | 58.7 |
| S6 | 5 | 3 | 0 | 2 | 5764 | 42.3 |

The control selected 5,688 tests. Only
`test_the_live_closure_stays_clear_of_every_exempt_install_tree` failed.
It also failed in S4. The separate test
`test_new_rule_and_instruction_links_exit_zero` caught S4.

**Seed limit.** No matching CI seed was available. The first local seed
build failed the closure check and a process timeout test. Both passed
when run directly. The second build failed only the closure check. The
failure reproduced with `CLAUDE_PLUGIN_ROOT` set to the Copilot CLI tree
(issue #8168). The seed job exited 1 and uploaded no database. This result
applies to the local backup only.

The frozen inputs are in `gate-latency-w8/selection-regression-sample.json`.
The seed and log hashes, test names and other failures are in
`gate-latency-w8/selection-regression-set4.json`. The earlier scoped
and unscoped records describe previous runs.

## Worker concurrency and alternatives

The `pre-pr-validation` job passes `--jobs 8` to run the gates in up
to eight worker processes. The parent reports the results in table order.
A lost result can run again in the parent. A pool timeout fails validation.

The comparison is in `gate-latency-w8/pre-pr-one-process-against-workers.json`.
It holds one hook-mode run of each kind on one clean tree, with the state and
the time of every gate in both runs:

| Run at `0f61ca1104` (2026-12-17) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 141.3 | 1.97 | 137 |
| 8 workers | 0 | 28.1 | 6.16 | 137 |

Both runs on 2026-12-17 returned the same 137 gate names in the same
order with identical states, reasons and finding counts. Each had 126
passes, eight skips and three advisory failures. The temporary worktree
check examined 2,889 entries in one process and 2,897 with workers.
The check reads the live temporary directory. Neither run had a blocking
failure. This comparison times only the pre-PR job. The paired hook
runs above determine the 120 s result.

The workers saved 113.2 s in this comparison. All validators kept their
existing enforcement. The following options would change what a developer
can verify locally.

| Option | Cost that kept it out |
|---|---|
| Retire a validator | The check is gone everywhere. It needs a proof for each validator that no consumer and no merge gate depends on it. |
| Cache a verdict for unchanged inputs | Each cached gate needs its whole input set named, and a test that a changed input drops the cached verdict. A missed input gives a false pass. |
| Move a validator to CI only | The developer learns of the failure after the push. Each moved gate needs a blocking CI job in the same pull request. |

Two gates that CI also runs still run in the hook: Tracked Conflict Markers
(`pr-validation.yml`) and Index Line Endings (`pytest.yml`, job
`line-endings-guard`). They are candidates for a move, not moved here.

No ADR records this change. ADR-104 holds the gate tiers and budgets. Its
list of gates does not change, and no sentence in it says that the gates run
one at a time.

## Historical worker count trials

One run of `pre_pr.py --compact` per row, in hook mode, in the main worktree
of this branch at `5c18e32cf5` on 2026-12-15. Two rounds, each exit 0. These
runs are not paired and not part of the scored sample. They show where more
workers stop paying.

| Workers | Round 1 (s) | Round 2 (s) | 1-minute load at start |
|---|---|---|---|
| 4 | 38.6 | 38.7 | 8.57, 9.42 |
| 8 | 27.7 | 27.9 | 8.66, 9.27 |
| 12 | 24.1 | 24.2 | 7.77, 7.71 |
| 16 | 22.5 | 22.6 | 8.28, 7.42 |

One process took 141.7 s in the same mode at `1e38b3c41e` on 2026-12-15. From 8 to 16
workers the run gains about 5 s and holds twice the processes on a host that
other work shares, so the hook passes 8. `pre_pr_jobs.requested_jobs` holds
the count to the CPUs of the host.

## Validator count and its cap

`tests/validation/test_validator_count_cap.py` fails when a count passes its
cap. It runs in the CI check `Run Python Tests`.

| Count | How it is taken | Measured | Cap |
|---|---|---|---|
| Pre-PR gates | Rows of `pre_pr_sequence._SEQUENCE`, the `Total Validations` figure that `pre_pr.py` prints | 137 at `9855c58d7d` (2026-12-15) | 137 |
| lefthook jobs | Every named job in `lefthook.yml`, in every hook and at every group depth | 77 at `9855c58d7d` (2026-12-15) | 77 |

The hook gained three file patterns in each of two smoke jobs between
`9855c58d7d` (2026-12-15) and arm A at `cff9edab67` (2026-12-17).
The gate registry did not change. Arm B changed the worker option
and comments in the hook. All three revisions had 77 named jobs.

At `0f61ca1104` on 2026-12-17 the 21 cap tests passed. In separate
in-memory checks, the live count tests rejected a 138th pre-PR gate
and a 78th hook job. Both passed again after restoring the inputs.
The suite also rejects unnamed jobs and entries in the legacy
`commands` and `scripts` maps, which the named job count would miss.

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in `gate-latency-w8-stages.md` are the record of that cost.
