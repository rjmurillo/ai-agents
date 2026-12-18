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

Set 7 replaces set 6 after the worker termination and stderr fixes.
See `gate-latency-w8-set-2.md` for the registration. Both arms used
matching edits on one 48-CPU Linux host and excluded `push-ref-policy`.
The 0.73 s probe from an earlier fixture cannot predict the time for a
push with all applicable jobs.

## Paired runs of the pre-push hook

On 2026-12-18 UTC the warm Python p95 over 20 pairs fell from 165.5 s
for arm A (`b3b27f5940`, 2026-12-17) to 55.6 s for arm B
(`bd57d1fac5`, 2026-12-17). Arm B met the 120 s target for this
sample. The individual reports name the fixture commits. The lookup
and serial Markdown records with the suffix `-set4.json` describe
the earlier measurements.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 20 | 163.9 | 165.5 | 163.4 | 167.4 | 165.5 | 167.4 |
| `python`, warm | B, after | 20 | 20 | 55.1 | 55.6 | 54.7 | 56.3 | 55.6 | 56.3 |
| `python`, cold | A, before | 3 | 3 | 166.4 | not given | 166.3 | 166.7 | not given | 166.7 |
| `python`, cold | B, after | 3 | 3 | 56.6 | not given | 55.6 | 59.4 | not given | 59.4 |
| `markdown`, warm | A, before | 5 | 5 | 148.7 | not given | 145.6 | 155.1 | not given | 155.1 |
| `markdown`, warm | B, after | 5 | 5 | 54.6 | not given | 54.2 | 56.0 | not given | 56.0 |
| `workflows`, warm | A, before | 5 | 5 | 200.4 | not given | 197.1 | 205.2 | not given | 205.2 |
| `workflows`, warm | B, after | 5 | 5 | 86.6 | not given | 83.8 | 87.1 | not given | 87.1 |

The nearest-rank p50 is the tenth smallest of 20 values.
The nearest-rank p95 is the second largest of the 20 warm Python runs.
The smaller samples support medians and ranges only. All 66 scored runs
and six warm-ups on 2026-12-18 UTC exited 0, with no tree changes or discarded
pairs. Combining the single-run reports changed no run status. The
instrument records CLI exclusions. The common exclusion here came from
the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

**Two sessions for `workflows`.** The method asks for one session. The
first session made 64 runs on 2026-12-18 and ended after B of workflow
pair 1 at 02:12 UTC. `measure.log` holds no error line at that point,
and the cause is not recorded. A second session started `measure.py`
again at 08:30 UTC on 2026-12-18. It kept the 64 runs on disk and made
the 8 runs of workflow pairs 2 to 5. So the unscored pair and scored
pair 1 come from the first session, and scored pairs 2 to 5 from the
second. The second session ran no unscored pair before pair 2. Arm A
took 197.1 s in pair 1 and 199.7 s to 205.2 s in pairs 2 to 5 on
2026-12-18. That is 2.6 s to 8.1 s more than pair 1. Arm B took 87.1 s
in pair 1 and 83.8 s to 86.9 s in pairs 2 to 5 on 2026-12-18. That is
0.2 s to 3.3 s less than pair 1. The local `origin/main` differed between
the sessions, as the section on later changes shows. The `workflows`
figures are a median and a range over two sessions, not one session.

- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `bd57d1fac5` (2026-12-17). `push-ref-policy` is left out in both arms. Its cost is outside this sample.
  The `python` class started 21 jobs in each run of both arms on 2026-12-18 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `workflow-local-run`.
  The `markdown` class started 19 jobs in each run of both arms on 2026-12-18 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`, `workflow-local-run`.
  The `workflows` class started 20 jobs in each run of both arms on 2026-12-18 UTC. The fixture did not start `hook-anchoring-e2e`, `plugin-load-e2e`, `python-lint-advisory`, `python-type-check`.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

The 2026-12-18 UTC load record includes both arms of each warm-up and scored
pair. The table covers scored runs. No run ended with a one-minute load above 32.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 3.19, 3.83, 10.03 | 1, 1, 7 | 2.98 | 0 |
| `python`, warm | B, after | 20 | 1.26, 1.60, 2.98 | 1, 1.5, 6 | 10.03 | 0 |
| `python`, cold | A, before | 3 | 4.25, 6.17, 13.57 | 1, 1, 11 | 8.38 | 0 |
| `python`, cold | B, after | 3 | 2.44, 3.04, 8.38 | 1, 1, 14 | 13.80 | 0 |
| `markdown`, warm | A, before | 5 | 4.00, 13.95, 14.83 | 1, 3, 6 | 25.86 | 105 |
| `markdown`, warm | B, after | 5 | 3.48, 7.75, 13.03 | 2, 2, 11 | 20.00 | 60 |
| `workflows`, warm | A, before | 5 | 3.02, 7.99, 15.56 | 2, 5, 14 | 18.04 | 0 |
| `workflows`, warm | B, after | 5 | 4.58, 5.66, 14.72 | 3, 8, 16 | 18.87 | 285 |

In each scored sample the median starting load was lower for B.
Each pair ran A first. The comparison does not isolate the effect
of run order on load. Three runs waited for the start threshold on
2026-12-18 UTC, 450 s in total: `markdown-head-02` for 60 s,
`markdown-base-03` for 105 s and `workflows-head-02` for 285 s. The
wait is outside the measured hook time. The wait of `workflows-head-02`
put 285 s between the two runs of that pair on 2026-12-18. The highest
one-minute load at the end of a run was 25.86 on 2026-12-18, after
`markdown-base-02`. See `gate-latency-w8/load-record.json` for all 72 runs.

### Time limits in the measured code

Arm B at `bd57d1fac5` (2026-12-17) holds these limits. The table names the source for each limit.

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
time. For a stalled gate, the caller prints up to the last 65,536 bytes
of flushed stderr. Workers unblock SIGTERM at startup.

All 72 pre-PR summaries on 2026-12-18 UTC had exit code 0 and no blocking
gate. Together they recorded 9,072 passes, 216 advisory failures and
576 skips. Skips comprised 288 `policy.already_run`, 144 `policy.ci_owned`,
72 `pr.unresolved` and 72 `policy.exempt`. No gate reported
`lookup.failed`. The longest `pre-pr-validation` jobs took 182.05 s in
`workflows-base-03` and 59.15 s in `workflows-head-03`.

### The measured commit and later changes

The fixture commits stayed fixed for all 72 runs on 2026-12-18 UTC.
The local `origin/main` moved under them. The times below are UTC, from
the reflog of `refs/remotes/origin/main`, read on 2026-12-18.

| Time (UTC) | `origin/main` | Runs at that time | Paths on the method's list |
|---|---|---|---|
| 2026-12-17 23:58 | `9a204c66d4` | none, the set started at 00:08 on 2026-12-18 | none |
| 2026-12-18 00:25 | `4a1ddc75f8` | warm Python, during B of scored pair 3 | 3 files under `scripts/validation/` |
| 2026-12-18 00:48 | `9b0da792a1` | warm Python, during B of scored pair 9 | none |
| 2026-12-18 04:20 to 08:04 | 5 moves, the last to `1ce8a80b6f` | none, no run from 02:12 to 08:30 | none |

By the base at the start of each run, warm Python pairs 1 to 3 ran
against `9a204c66d4` (2026-12-17), pairs 4 to 9 against `4a1ddc75f8`
(2026-12-18) and pairs 10 to 20 against `9b0da792a1` (2026-12-18).
The arm B median was 55.1 s in each of those three groups on 2026-12-18.
The arm A medians were 164.3 s, 163.7 s and 164.1 s on 2026-12-18.
Cold Python, Markdown and workflow pairs 0 and 1 ran against
`9b0da792a1` (2026-12-18). Workflow pairs 2 to 5 ran against
`1ce8a80b6f` (2026-12-18).

Both arms kept the original fixture commits for the entire set. Gates
that read the live base reference could see each new commit. The paired
times describe the fixtures, not a tree with those commits merged in.

After the set, merge `b32da99dd9` (2026-12-18) brought `origin/main` at
`1ce8a80b6f` (2026-12-18) into this branch. The range
`b3b27f5940..1ce8a80b6f` holds 9 commits on 2026-12-18. On the method's
list it changes 3 files on 2026-12-18, all from `4a1ddc75f8`:
`scripts/validation/check_skill_rewrite_evidence.py`,
`scripts/validation/skill_rewrite_owner_read.py` and
`scripts/validation/skill_rewrite_trust_grants.py`. This branch does not
edit those files. None is the gate runner, the worker pool or the
instrument. The first is the gate `Skill Rewrite Evidence (ADR-127)`.
Its warm Python medians on 2026-12-18 were 0.43 s in arm A and 1.68 s in
arm B, both measured before the merge. No run timed the merged tree.
The method says that a merge of `origin/main` does not void the numbers.

The actual branch push must include the merged base and all applicable
jobs. A hook time over 120 s on that push requires a new measurement
of arm B under the registered method.

Check the branch for changes to the measured paths outside merges.

```text
git log --oneline --first-parent --no-merges bd57d1fac5..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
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

| Run at `bd57d1fac5` (2026-12-17) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 139.8 | 10.43 | 137 |
| 8 workers | 0 | 27.2 | 2.09 | 137 |

Both runs on 2026-12-18 UTC returned the same 137 gate names in the same
order with identical states, reasons and finding counts. Each had 126
passes, eight skips and three advisory failures. The temporary worktree
check examined 3,138 entries in one process and 3,141 with workers.
The check reads the live temporary directory. The record lists each
difference between the runs in its `gates_whose_..._differs` fields.
That examined count is the only entry. Neither run had a blocking
failure. This comparison times only the pre-PR job. The paired hook
runs above determine the 120 s result.

The workers saved 112.6 s in this comparison. All validators kept their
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
`9855c58d7d` (2026-12-15) and arm A at `b3b27f5940` (2026-12-17).
The gate registry did not change. Arm B changed the worker option
and comments in the hook. All three revisions had 77 named jobs.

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

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in `gate-latency-w8-stages.md` are the record of that cost.
