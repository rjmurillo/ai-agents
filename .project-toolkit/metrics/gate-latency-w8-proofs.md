---
type: metrics
id: gate-latency-w8-proofs
title: Selection proof, worker comparison and validator count cap for workstream W8
created: 2026-12-18
status: draft
---
<!-- # taste-lint: ignore file-size, the proofs of each measured commit; the claims ledger of ADR-134 reads sentences of this file by command, so splitting breaks those rows. -->

# Selection proof, worker comparison and validator count cap for workstream W8

The paired times of the pre-push hook are in `gate-latency-w8-results.md`.
This file holds the other results of the workstream: the selection proof,
the comparison of one process against workers, the worker count trials and
the validator count cap. The latest validation covers `eaebb3abf6`
(2026-12-24 UTC), arm B of set 11. The earlier proofs cover `ce39d5d9ea`
(2026-12-24 UTC), arm B of the void set 10, `377dad4f3f` (2026-12-23 UTC),
arm B of the void set 9, `676452d9b4` (2026-12-23 UTC), arm B of the void
set 8, `aed1e67cad` (2026-12-20 UTC) and `bd57d1fac5`
(2026-12-17), arm B of the void set 7.

## Validation of set 11 on 2026-12-26 UTC

This is local evidence only. The seed is a local build, and no hosted CI
run produced these results.

`scripts/validation/testmon_seed_build.py`, which built the earlier seeds,
left `origin/main` in #8432 (2026-12-24). This seed comes from the selection
command itself, run with `AI_AGENTS_TESTMON_BUILD_BUDGET_SECONDS`. It exited
0 with every partition complete at `eaebb3abf6` (2026-12-24 UTC). Each run of
the selection command started from the same SQLite backup of that seed. The
clean control selected 6,090 tests on 2026-12-26 with zero failures. The 26
registered selectors expanded to 27 direct test cases on 2026-12-26, all of
which passed on the clean tree. After reversing one fix at a time, the
selection caught all six regressions.

| Item | Listed | Failed only after reversal | Also failed in control | Unselected | Tests selected | Seconds |
|---|---|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 | 6382 | 55.0 |
| S2 | 5 | 5 | 0 | 0 | 6235 | 58.0 |
| S3 | 4 | 4 | 0 | 0 | 6387 | 60.0 |
| S4 | 2 | 2 | 0 | 0 | 6198 | 68.3 |
| S5 | 5 | 5 | 0 | 0 | 6320 | 60.9 |
| S6 | 5 | 3 | 0 | 2 | 6172 | 58.8 |

Across the six reversals of set 11 on 2026-12-26, 24 of the 26 listed
selectors produced a failure with a test name absent from the control log.
The receipt holds the rule of that count (`selector_rule`). The 2 selectors
with no failure are in S6: the selection did not run them, as in set 10. The
longest run took 68.3 s against the selection limit of 180 s
(`git_hook_policy.ON_DEMAND_SELECTION_TIMEOUT_SECONDS`). The sample consists
of six handpicked fixes. It cannot estimate the miss rate on other changes.
Pre-push does not start this selection. It is the on-demand run of a
developer.

The receipt also holds the comparison of one process against 8 workers. That
comparison ran at `86f9f5acf1` (2026-12-26), which differs from `eaebb3abf6`
(2026-12-24) in files under `.project-toolkit/metrics/` only. The section on
worker concurrency below gives its numbers.

[Validation receipt](gate-latency-w8/validation-eaebb3abf6.json)

## Validation of set 10 on 2026-12-24 UTC

This section covers `ce39d5d9ea` (2026-12-24 UTC), arm B of set 10. Set 10 is
void, and the section stays as the record of that commit.

This is local evidence only. The seed is a local build, and no hosted CI
run produced these results.

The local seed build exited 0 and completed every partition at `ce39d5d9ea`
(2026-12-24 UTC). Each run of the selection command started from the same
SQLite backup of that seed. The clean control selected 6,005 tests on
2026-12-24 with zero failures. The 26 registered selectors expanded to 27
direct test cases on 2026-12-24, all of which passed on the clean tree. After
reversing one fix at a time, the selection caught all six regressions.

| Item | Listed | Failed only after reversal | Also failed in control | Unselected | Tests selected | Seconds |
|---|---|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 | 6297 | 54.9 |
| S2 | 5 | 5 | 0 | 0 | 6150 | 54.5 |
| S3 | 4 | 4 | 0 | 0 | 6302 | 61.5 |
| S4 | 2 | 2 | 0 | 0 | 6105 | 83.4 |
| S5 | 5 | 5 | 0 | 0 | 6235 | 61.8 |
| S6 | 5 | 3 | 0 | 2 | 6087 | 56.6 |

Across the six reversals of set 10 on 2026-12-24, 24 of the 26 listed
selectors produced a failure with a test name absent from the control log.
The receipt holds the rule of that count (`selector_rule`). One selector of
S4 names a parametrized test. The 2 selectors with no failure are in S6: the
selection did not run them. The longest run took 83.4 s against the
selection limit of 180 s
(`git_hook_policy.ON_DEMAND_SELECTION_TIMEOUT_SECONDS`). The sample consists
of six handpicked fixes. It cannot estimate the miss rate on other changes.

The receipt also holds the comparison of one process against 8 workers of
2026-12-24 UTC. That comparison ran at `c2cf32ab34` (2026-12-24), which
differs from `ce39d5d9ea` (2026-12-24) in `gate-latency-w8-set-2.md` only.
The section on worker concurrency below gives its times.

[Validation receipt](gate-latency-w8/validation-ce39d5d9ea.json)

## Validation of set 9 on 2026-12-24 UTC

This section covers `377dad4f3f` (2026-12-23 UTC), arm B of set 9. Set 9 is
void, and the section stays as the record of that commit.

This is local evidence only. The seed is a local build, and no hosted CI
run produced these results.

The local seed build exited 0 and completed every partition at `377dad4f3f`
(2026-12-23 UTC). Each run of the selection command started from the same
SQLite backup of that seed. The clean control selected 5,932 tests on
2026-12-24 with zero failures. The 26 registered selectors expanded to 27
direct test cases on 2026-12-24, all of which passed on the clean tree. After
reversing one fix at a time, the selection caught all six regressions.

| Item | Listed | Failed only after reversal | Also failed in control | Unselected | Tests selected | Seconds |
|---|---|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 | 6220 | 56.9 |
| S2 | 5 | 5 | 0 | 0 | 6077 | 60.4 |
| S3 | 4 | 4 | 0 | 0 | 6227 | 61.1 |
| S4 | 2 | 2 | 0 | 0 | 6032 | 69.7 |
| S5 | 5 | 5 | 0 | 0 | 6162 | 70.8 |
| S6 | 5 | 3 | 0 | 2 | 6014 | 58.7 |

Across the six reversals on 2026-12-24, 24 of the 26 listed selectors produced
a failure with a test name absent from the control log. The receipt holds the
rule of that count (`selector_rule`). One selector of S4 names a parametrized
test. The 2 selectors with no failure are in S6: the selection did not run
them. The longest run took 70.8 s against the selection limit of 180 s
(`git_hook_policy.ON_DEMAND_SELECTION_TIMEOUT_SECONDS`). The sample consists of
six handpicked fixes. It cannot estimate the miss rate on other changes.

The receipt also holds the comparison of one process against 8 workers at
`377dad4f3f` on 2026-12-24 UTC. The section on worker concurrency below gives
its numbers.

[Validation receipt](gate-latency-w8/validation-377dad4f3f.json)

## Validation on 2026-12-23 UTC

This section covers `676452d9b4` (2026-12-23 UTC), arm B of set 8. Set 8 is
void, and the section stays as the record of that commit.

This is local evidence only. The seed is a local build, and no hosted CI
run produced these results.

The local seed build exited 0 and completed every partition at `676452d9b4`
(2026-12-23 UTC). Each run of the selection command started from the same
SQLite backup of that seed. The clean control selected 5,932 tests on
2026-12-23 with zero failures. The 26 registered selectors expanded to 27
direct test cases on 2026-12-23, all of which passed on the clean tree. After
reversing one fix at a time, the selection caught all six regressions.

| Item | Listed | Failed only after reversal | Also failed in control | Unselected | Tests selected | Seconds |
|---|---|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 | 6220 | 56.4 |
| S2 | 5 | 5 | 0 | 0 | 6077 | 56.2 |
| S3 | 4 | 4 | 0 | 0 | 6227 | 56.4 |
| S4 | 2 | 2 | 0 | 0 | 6032 | 64.4 |
| S5 | 5 | 5 | 0 | 0 | 6162 | 64.9 |
| S6 | 5 | 3 | 0 | 2 | 6014 | 56.3 |

Across the six reversals on 2026-12-23, 24 of the 26 listed selectors produced
a failure with a test name absent from the control log. The receipt holds the
rule of that count (`selector_rule`). One selector of S4 names a parametrized
test. The 2 selectors with no failure are in S6: the selection did not run
them. The longest run took 64.9 s against the selection limit of 180 s
(`git_hook_policy.ON_DEMAND_SELECTION_TIMEOUT_SECONDS`). The sample consists of
six handpicked fixes. It cannot estimate the miss rate on other changes.

The receipt also holds the comparison of one process against 8 workers at
`676452d9b4` (2026-12-23 UTC). The section on worker concurrency below gives
its numbers in one paragraph.

[Validation receipt](gate-latency-w8/validation-676452d9b4.json)

## Validation on 2026-12-20 UTC

The local seed completed every partition at `aed1e67cad`. Each run of the
selection command used the same SQLite backup. The clean control selected
5,729 tests with zero failures. The 26 registered selectors expanded to 27
direct test cases, all of which passed on the clean tree. After reversing
one fix at a time, the selector caught all six regressions. Across the six
reversals, 24 of the 26 listed selectors produced a failure with a test name
absent from the control log at `aed1e67cad` (2026-12-20 UTC). One selector of S4
names a parametrized test, and its two cases failed. The first count of this
receipt matched whole names only and gave 23 of 26 on 2026-12-20; the receipt
now holds the rule it counts by (`selector_rule`). The 2 selectors with no
failure are in S6. Every run completed within the selection budget.

The serial and eight-worker hook-mode pre-PR runs each exited 0. All 138 gates
matched in order, state, reason and finding count. The pool accepted 132 gates,
with eight workers and zero fallbacks to the caller. This comparison covers
the pre-PR job. Set 11 in `gate-latency-w8-results.md` holds the paired
pre-push timing.

[Validation receipt](gate-latency-w8/validation-aed1e67cad.json)

## Affected-test selection on the regression sample

On 2026-12-18 UTC the local selection command caught all six regressions
at `bd57d1fac5` (2026-12-17). Of the 26 listed tests, 23 failed only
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
directly on the clean tree. The seven runs with the new local database
finished within the limit. The 17 checked inputs of the replay are
unchanged from `bd57d1fac5` (2026-12-17) to merge `b32da99dd9` (2026-12-18).

| Item | Listed | Failed only after reversal | Also failed in control | Unselected | Tests selected | Seconds |
|---|---|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 | 5976 | 43.0 |
| S2 | 5 | 5 | 0 | 0 | 5833 | 46.6 |
| S3 | 4 | 4 | 0 | 0 | 5854 | 51.5 |
| S4 | 2 | 1 | 1 | 0 | 5786 | 55.9 |
| S5 | 5 | 5 | 0 | 0 | 5900 | 57.0 |
| S6 | 5 | 3 | 0 | 2 | 5764 | 42.2 |

The control selected 5,688 tests. Only
`test_the_live_closure_stays_clear_of_every_exempt_install_tree` failed.
It also failed in S4. The separate test
`test_new_rule_and_instruction_links_exit_zero` caught S4.

**Seed limit.** An earlier control used the set 4 database after
`pyproject.toml` and `uv.lock` changed. The tests partition hit its
180 s limit. No reversal used that database in set 7.

No matching CI seed was available. The local build at `bd57d1fac5`
(2026-12-17) completed all partitions. Only the closure test failed
(issue #8168). The build exited 1 and uploaded no database. The replay
used a local SQLite backup from this build. It shows what testmon
selected locally and does not establish a hosted CI result.

The frozen inputs are in `gate-latency-w8/selection-regression-sample.json`.
The seed and log hashes, test names and other failures are in
`gate-latency-w8/selection-regression-set7.json`. The other records
describe earlier runs.

## Worker concurrency and alternatives

The `pre-pr-validation` job passes `--jobs 8` to run the gates in up
to eight worker processes. The parent reports the results in table order.
A lost result can run again in the parent. A pool timeout fails validation.

The comparison is in `gate-latency-w8/pre-pr-one-process-against-workers.json`.
It holds one hook-mode run of each kind on one clean tree. Each gate row
gives the state, the reason, the finding count, the examined count and the
time in both runs.

| Run at `86f9f5acf1` (2026-12-26) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 176.5 | 11.64 | 138 |
| 8 workers | 0 | 35.5 | 9.82 | 138 |

`86f9f5acf1` (2026-12-26) differs from `eaebb3abf6` (2026-12-24), arm B of set 11, in
files under `.project-toolkit/metrics/` only. The two runs followed the paired
session, which ended at 23:36 UTC on 2026-12-25.

Both runs on 2026-12-26 UTC returned the same 138 gate names in the same order
with identical states, reasons and finding counts. Each had 128 passes,
8 skips and 2 advisory failures. The pool took 132 gates with 8 workers on
2026-12-26, and no gate ran in the caller. The examined count differs in 1 row: `validate_tmp_worktrees` examined 17,327 entries in one process and 17,428 with workers.
The record lists each difference between the runs in its
`gates_whose_..._differs` fields. Neither run had a blocking failure. This
comparison times only the pre-PR job. The paired hook runs in
`gate-latency-w8-results.md` determine the 120 s result.

The comparison at `c2cf32ab34` (2026-12-24), one commit after arm B of the
void set 10, took 178.2 s in one process and 35.5 s with 8 workers on
2026-12-24 UTC, at 1-minute loads of 12.49 and 9.39. Its 138 gate rows matched
in the same way, and its temporary worktree check examined 7,864 and 7,883
entries. Its record stays as
`gate-latency-w8/pre-pr-one-process-against-workers-ce39d5d9ea.json`.

The comparison at `377dad4f3f` (2026-12-23), arm B of the void set 9, took
190.5 s in one process and 34.0 s with 8 workers on 2026-12-24 UTC, at
1-minute loads of 12.88 and 5.40. Its 138 gate rows matched in the same way,
and its temporary worktree check examined 1,602 and 1,608 entries. Its
record stays as
`gate-latency-w8/pre-pr-one-process-against-workers-377dad4f3f.json`.

The comparison at `676452d9b4` (2026-12-23), arm B of the void set 8, took
165.9 s in one process and 30.8 s with 8 workers on 2026-12-23 UTC, at
1-minute loads of 7.33 and 2.20. Its 138 gate rows matched in the same way,
and its temporary worktree check examined 954 and 958 entries. Its record
stays as
`gate-latency-w8/pre-pr-one-process-against-workers-676452d9b4.json`.

The earlier comparison at `bd57d1fac5` (2026-12-17) took 139.8 s in one
process and 27.2 s with 8 workers on 2026-12-18 UTC, at 1-minute loads of
10.43 and 2.09. Its 137 gate rows matched in the same way on 2026-12-18,
and its temporary worktree check examined 3,138 and 3,141 entries. Its
record stays as
`gate-latency-w8/pre-pr-one-process-against-workers-bd57d1fac5.json`.

The workers saved 141.0 s in the comparison at `86f9f5acf1` on 2026-12-26. All validators
kept their existing enforcement. The following options would change what a developer
can verify locally.

| Option | Cost that kept it out |
|---|---|
| Retire a validator | The check is gone everywhere. It needs a proof for each validator that no consumer and no merge gate depends on it. |
| Cache a verdict for unchanged inputs | Each cached gate needs its whole input set named, and a test that a changed input drops the cached verdict. A missed input gives a false pass. |
| Move a validator to CI only | The developer learns of the failure after the push. Each moved gate needs a blocking CI job in the same pull request. |

Two gates that CI also runs still run in the hook: Tracked Conflict Markers
(`pr-validation.yml`) and Index Line Endings (`pytest.yml`, job
`line-endings-guard`). They are candidates for a move, not moved here.

ADR-134 (`.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`)
records this change: the worker pool, its invariant and guards, the time
limit, the fetch lock, and the designs that were not chosen. Those include
three more than the table above: threads in one process, several Lefthook
jobs, and a pool with no deadline. None of the three was measured, and the
ADR gives the reason from the code for each. ADR-104 holds the gate tiers and
budgets. Its list of gates does not change.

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

## Runs with the CPUs limited, 2026-12-21 UTC

One run of the `pre-pr-validation` job command per row at `84762e298d`
(2026-12-21 UTC), with the environment of the job, under `taskset`. The host
is the 48-CPU measurement host with its CPUs limited by affinity. It is not a
host with few CPUs: memory, disk and CPU speed are those of the large host.
The runs are not paired and not part of a scored sample. The record is
`gate-latency-w8/cpu-limited-84762e298d.json`.

| CPUs allowed | Workers | Job (s) | Exit | 1-minute load at start | Pool timeout rows |
|---|---|---|---|---|---|
| 4 | 4 | 64.6 | 0 | 33.12 | 0 |
| 2 | 2 | 108.8 | 0 | 24.08 | 0 |

Both runs end under the pool deadline of 210 s
(`pre_pr_pool_deadline.POOL_SECONDS`), the run with 2 workers by 101.2 s. Both
started above 16.0, the start limit of the paired method. With one CPU,
`pre_pr_jobs.requested_jobs` returns 1, no pool opens and no pool deadline
applies, so 2 workers is the smallest pool.

## Validator count and its cap

`tests/validation/test_validator_count_cap.py` fails when a count passes its
cap. It runs in the CI check `Run Python Tests`.

| Count | How it is taken | Measured | Cap |
|---|---|---|---|
| Pre-PR gates | Rows of `pre_pr_sequence._SEQUENCE`, which equals the `Total Validations` figure that a full `pre_pr.py` run prints | 138 at `e9cd3daffa` (2026-12-20 UTC) | 138 |
| lefthook jobs | Every named job in `lefthook.yml`, in every hook and at every group depth | 77 at `9855c58d7d` (2026-12-15) | 77 |

The hook gained three file patterns in each of two smoke jobs between
`9855c58d7d` (2026-12-15) and arm A at `b3b27f5940` (2026-12-17).
The gate registry did not change between those earlier commits. Arm B
changed the worker option and comments in the hook. All three revisions
had 77 named jobs.

On 2026-12-18 the 21 cap tests passed at `b32da99dd9`, the merge of
`origin/main`. The live counts there on 2026-12-18 were 137 gates and
77 named jobs. In separate in-memory checks on 2026-12-18, one more gate
made `test_pre_pr_gates_are_within_the_cap` fail with
`138 pre-PR gates against a cap of 137: remove or merge 1`. One more
named job made `test_lefthook_jobs_are_within_the_cap` fail with
`78 lefthook jobs against a cap of 77: remove or merge 1`. Both tests
passed again with the live inputs. The suite also rejects unnamed jobs
and entries in the legacy `commands` and `scripts` maps, which the
named job count would miss.

Before the count limit landed, PR #8249 added the Skill Reference Review
Dates advisory to main. Importing `e9cd3daffa` (2026-12-20 UTC) with the
original cap made the live count test report 138 against 137. The cap now
matches the gate count at that commit. The hook cap stays at 77.

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The caps track the registry sizes and do not measure the cost of
individual gates. The per-stage
tables in `gate-latency-w8-stages.md` are the record of that cost.
