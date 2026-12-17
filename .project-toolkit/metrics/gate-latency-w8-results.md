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

Set 6 replaces set 5 after the worker startup and compact output
fixes. See `gate-latency-w8-set-2.md` for the registration. Both arms
used matching edits on one 48-CPU Linux host and excluded
`push-ref-policy`. The 0.73 s probe from an earlier fixture cannot
predict the time for a push with all applicable jobs.

## Paired runs of the pre-push hook

On 2026-12-17 the warm Python p95 over 20 pairs fell from 169.1 s
for arm A (`3d741045c3`, 2026-12-17) to 57.9 s for arm B
(`6e7e5133d3`, 2026-12-17). Arm B met the 120 s target for this
sample. The individual reports name the fixture commits. The lookup
and serial Markdown records with the suffix `-set4.json` describe
the earlier measurements.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 20 | 164.7 | 169.1 | 164.1 | 173.7 | 169.1 | 173.7 |
| `python`, warm | B, after | 20 | 20 | 55.2 | 57.9 | 54.7 | 59.4 | 57.9 | 59.4 |
| `python`, cold | A, before | 3 | 3 | 164.8 | not given | 163.9 | 167.1 | not given | 167.1 |
| `python`, cold | B, after | 3 | 3 | 54.9 | not given | 54.8 | 55.0 | not given | 55.0 |
| `markdown`, warm | A, before | 5 | 5 | 145.3 | not given | 145.1 | 146.5 | not given | 146.5 |
| `markdown`, warm | B, after | 5 | 5 | 53.8 | not given | 53.6 | 55.2 | not given | 55.2 |
| `workflows`, warm | A, before | 5 | 5 | 191.2 | not given | 190.6 | 192.3 | not given | 192.3 |
| `workflows`, warm | B, after | 5 | 5 | 81.9 | not given | 81.2 | 82.2 | not given | 82.2 |

The nearest-rank p50 is the tenth smallest of 20 values.
The nearest-rank p95 is the second largest of the 20 warm Python runs.
The smaller samples support medians and ranges only. All 66 scored runs
and six warm-ups on 2026-12-17 exited 0, with no tree changes or discarded
pairs. Combining the single-run reports changed no run status. The
instrument records CLI exclusions. The common exclusion here came from
the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `6e7e5133d3` (2026-12-17). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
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
| `python`, warm | A, before | 20 | 3.44, 5.36, 13.26 | 1, 2, 14 | 9.95 | 0 |
| `python`, warm | B, after | 20 | 1.46, 2.32, 9.95 | 1, 1.5, 15 | 13.26 | 0 |
| `python`, cold | A, before | 3 | 3.85, 4.09, 10.48 | 1, 2, 3 | 2.32 | 0 |
| `python`, cold | B, after | 3 | 1.42, 2.09, 2.32 | 1, 1, 1 | 10.48 | 0 |
| `markdown`, warm | A, before | 5 | 3.91, 5.17, 9.91 | 1, 3, 4 | 3.33 | 0 |
| `markdown`, warm | B, after | 5 | 1.46, 2.59, 3.33 | 1, 1, 2 | 9.91 | 0 |
| `workflows`, warm | A, before | 5 | 2.82, 3.42, 8.30 | 1, 1, 4 | 3.64 | 0 |
| `workflows`, warm | B, after | 5 | 1.44, 1.85, 3.64 | 1, 1, 2 | 5.55 | 0 |

In each scored sample the median starting load was lower for B.
Each pair ran A first. The comparison does not isolate the effect
of run order on load. No run waited for the start threshold.
See `gate-latency-w8/load-record.json` for all 72 runs.

### Time limits in the measured code

Arm B at `6e7e5133d3` (2026-12-17) holds these limits. The table names the source for each limit.

| Limit | Source | Value |
|---|---|---|
| One submission | `scripts/validation/pre_pr_pool.py`, `START_SECONDS` | 30.0 s |
| Shared deadline for startup, waits and shutdown | `scripts/validation/pre_pr_pool.py`, `POOL_SECONDS` | 210.0 s |
| Output of one gate stream that a worker returns in memory | `scripts/validation/pre_pr_pool_worker.py`, `STREAM_LIMIT` | 65,536 characters |
| Time a stopping worker gets before the hard exit | `scripts/validation/pre_pr_pool_worker.py`, `STOP_GRACE_SECONDS` | 10.0 s |
| One issue lookup | `scripts/validation/active_plan_closeout.py`, `GH_TIMEOUT_SECONDS` | 30 s |
| Affected-test selection | `scripts/validation/git_hook_policy.py`, `PRE_PUSH_SELECTION_TIMEOUT_SECONDS` | 180 s |
| The `pre-pr-validation` job | `lefthook.yml`, `timeout` | 9m |

A spawned worker inherits the caller's environment at launch. It writes
large streams to files. In compact mode, the caller also spools stdout
above 65,536 bytes. A lost result before the deadline can run again in
the caller. A timeout fails validation. After a result timeout, the
caller reports completed results and labels unfinished waits as caller
time.

All 72 pre-PR summaries on 2026-12-17 had exit code 0 and no blocking
gate. Together they recorded 9,072 passes, 216 advisory failures and
576 skips. Skips comprised 288 `policy.already_run`, 144 `policy.ci_owned`,
72 `pr.unresolved` and 72 `policy.exempt`. No gate reported
`lookup.failed`. The longest `pre-pr-validation` jobs took 170.40 s in
`workflows-base-00` and 55.69 s in `workflows-head-01`.

### The measured commit and later changes

The local `origin/main` advanced from `3d741045c3` to `b3b27f5940` on
2026-12-17 at 20:21 UTC during the unscored Python warm-up in A.
That range updated the Anthropic dependency from 2.19.0 to 2.20.0 in
`pyproject.toml` and `uv.lock`. These are the only two paths on the
method's list changed by the base update. Both arms kept the original
fixture commits and 2.19.0 for the entire run. Gates that read the
live base reference could see the new commit. The paired times describe
the fixtures before the dependency merge.

The actual branch push must include the merged base and all applicable
jobs. A hook time over 120 s on that push requires a new measurement
of arm B under the registered method.

Check the branch for changes to the measured paths outside merges.

```text
git log --oneline --first-parent --no-merges 6e7e5133d3..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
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

## Affected-test selection on the regression sample

This local replay used `0f61ca1104` (2026-12-17), the candidate for
set 4. The selection command, hook configuration, project and lock
files, frozen sample, listed source files and test files are unchanged
at `6e7e5133d3` (2026-12-17). The replay does not establish a CI result.

On 2026-12-17, the local selection command caught all six regressions at
`0f61ca1104`. Of the 26 listed tests, 23 failed only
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
the time of every gate in both runs.

| Run at `6e7e5133d3` (2026-12-17) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 139.6 | 1.88 | 137 |
| 8 workers | 0 | 27.2 | 1.66 | 137 |

Both runs on 2026-12-17 returned the same 137 gate names in the same
order with identical states, reasons and finding counts. Each had 126
passes, eight skips and three advisory failures. The temporary worktree
check examined 3,056 entries in one process and 3,059 with workers.
The check reads the live temporary directory. Neither run had a blocking
failure. This comparison times only the pre-PR job. The paired hook
runs above determine the 120 s result.

The workers saved 112.4 s in this comparison. All validators kept their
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
`9855c58d7d` (2026-12-15) and arm A at `3d741045c3` (2026-12-17).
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
