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

Set 7 replaces set 6 after the worker termination and stderr fixes.
See `gate-latency-w8-set-2.md` for the registration. Both arms used
matching edits on one 48-CPU Linux host and excluded `push-ref-policy`.
The 0.73 s probe from an earlier fixture cannot predict the time for a
push with all applicable jobs.

Set 7 is void under the rule in the method. Commit `35c6cb33ce`
(2026-12-18) changed files under `scripts/validation/` after the measured
commit `bd57d1fac5` (2026-12-17). The figures in this file describe
`bd57d1fac5`, not the head of the branch.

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
Later commits of this branch moved three sources and kept the values: at `8f8f45aa56` (2026-12-19) `START_SECONDS` and `POOL_SECONDS` are in `scripts/validation/pre_pr_pool_deadline.py`, and `STOP_GRACE_SECONDS` is in `scripts/validation/pre_pr_pool_stop.py`.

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
