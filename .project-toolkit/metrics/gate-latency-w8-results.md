---
type: metrics
id: gate-latency-w8-results
title: Results of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: superseded
---

# Results of the paired pre-push latency runs for workstream W8

The method is in `gate-latency-w8.md`. It was committed before any scored run.

## Paired runs of the whole pre-push hook

The second set is void for the current code. The lock change in
`7c4e633dfa` (2026-12-16) requires new measurements under the method.
The figures below describe the historical second set only. On 2026-12-16 the warm Python p95 fell
from 173.5 s to 61.6 s over 20 kept pairs. Arm B also took 61.6 s at p95
across all 22 scored pairs. The first set is void. See `gate-latency-w8-set-2.md`
for the worker startup fix and the registration of the second set.

Arm A used `2638cc2d8e` and arm B used `ca6a89434d` (both 2026-12-15).
Each sample alternated A and B on the same 48-CPU host. Each report names
the fixture commit on top of the measured commit. Times cover the hook
except for the one job excluded in both arms by the method.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 22 | 20 | 168.4 | 173.5 | 166.9 | 173.9 | 218.7 | 256.8 |
| `python`, warm | B, after | 22 | 20 | 55.2 | 61.6 | 54.7 | 62.2 | 61.6 | 62.2 |
| `python`, cold | A, before | 3 | 3 | 171.8 | not given | 167.8 | 172.5 | not given | 172.5 |
| `python`, cold | B, after | 3 | 3 | 56.1 | not given | 55.1 | 57.1 | not given | 57.1 |
| `markdown`, warm | A, before | 5 | 5 | 149.9 | not given | 147.0 | 163.2 | not given | 163.2 |
| `markdown`, warm | B, after | 5 | 5 | 54.1 | not given | 53.2 | 54.9 | not given | 54.9 |
| `workflows`, warm | A, before | 5 | 5 | 193.6 | not given | 193.1 | 195.2 | not given | 195.2 |
| `workflows`, warm | B, after | 5 | 5 | 81.5 | not given | 81.3 | 82.0 | not given | 82.0 |

- The nearest-rank p95 is the second largest of 20 values. The smaller
  samples have too few pairs for a p95 claim.
- The one-minute load exceeded 32 at the end of arm A in warm Python pairs
  17 and 19 on 2026-12-16. The rule excludes both arms of each pair.
  Pairs 21 and 22 replaced them. The every-run columns include both exclusions.
- All 70 scored runs on 2026-12-16 exited 0 with status `complete`. No status
  changed when the reports were combined. Six warm-up runs also exited 0.
- Cold Python medians exceeded warm medians by 3.4 s in arm A and 0.9 s in
  arm B. Only the three local caches listed in the method were cold.

- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `ca6a89434d` (2026-12-15). `push-ref-policy`
  is left out in both arms. Its cost is outside this sample. Three more jobs did not start in the `python`
  class, because their `glob` matches no file of the fixture change:
  `workflow-local-run`, `hook-anchoring-e2e`, and `plugin-load-e2e`. The
  `markdown` and `workflows` classes also start no `python-lint-advisory` and
  no `python-type-check`, and the `workflows` class starts
  `workflow-local-run`. Each class ran the same jobs in both arms.
- **Fewer CPUs.** This host has 48 CPUs. `--jobs 8` is held to the CPU count,
  and no figure here describes a host with fewer than 8 CPUs.
- **Rollback.** Remove `--jobs 8` from the `pre-pr-validation` job in
  `lefthook.yml`. The gates then run in one process, as in arm A.

The reports are in `gate-latency-w8/`, one JSON file and one Markdown file per
arm and sample: `pre-push-python-warm-base`, `pre-push-python-warm-head`, and
the same pairs for `python-cold`, `markdown-warm`, and `workflows-warm`. The
times of each stage and of each gate are in `gate-latency-w8-stages.md`.

### Load on the host

`gate-latency-w8/load-record.json` has one row per run: the start time, the
load averages, the running tasks, the CPU pressure, the wait for the start
rule, the status, and the wall clock. This table sums up the scored runs of 2026-12-16.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 22 | 4.24, 6.96, 15.32 | 1, 2, 29 | 64.48 | 45 |
| `python`, warm | B, after | 22 | 1.60, 4.29, 13.99 | 1, 2, 7 | 23.46 | 285 |
| `python`, cold | A, before | 3 | 6.04, 8.29, 10.88 | 2, 2, 2 | 5.38 | 0 |
| `python`, cold | B, after | 3 | 1.82, 4.24, 5.38 | 1, 7, 8 | 10.88 | 0 |
| `markdown`, warm | A, before | 5 | 3.88, 9.69, 12.26 | 1, 2, 3 | 13.09 | 0 |
| `markdown`, warm | B, after | 5 | 1.58, 4.59, 13.09 | 1, 2, 8 | 10.78 | 0 |
| `workflows`, warm | A, before | 5 | 2.28, 3.20, 4.11 | 1, 1, 2 | 1.63 | 0 |
| `workflows`, warm | B, after | 5 | 1.21, 1.35, 1.63 | 1, 1, 2 | 4.11 | 0 |

The order was fixed. Warm Python runs in arm B started at a lower median
load than those in arm A. The load rule does not control for this difference.

### The measured commit and later changes

The second set measured `ca6a89434d` (2026-12-15). This command checks for
later changes to the hook, its environment, the runner or the instrument.

```text
git log --oneline --first-parent --no-merges ca6a89434d..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

The merge from `origin/main` brought in `2638cc2d8e..90008e0fa2` (2026-12-17 UTC).
On the method's list the range changes `pyproject.toml`, `uv.lock`,
`scripts/validation/unused_arguments_baseline.txt` and
`scripts/validation/validate_review_marker.py`. It leaves `lefthook.yml` and
the pre-PR gate sequence unchanged. The paired figures apply to the measured
commits only.

### Two departures from the method

- **Layout of the JSON reports.** The method says that the instrument's
  `write_json` writes the reports. It does, and each file is then laid out
  again with one run and one summary per line. `write_json` gives each job
  sample eight lines, and the file-size check of the review fails a data file
  above 500 lines. The layout step stops when the new file does not load to
  the same value, so no value differs.
- **The time of the real push.** The method says that Results gives the time
  lefthook reports for the push of the pull request head. Record that time in the
  pull request description. The push needs the review
  marker at the branch head, and a commit after the marker makes the marker
  stale.

## Affected-test selection on the regression sample

Selection caught 6 of 6 sample items with the unscoped command, at commit `5e67f010ab` on 2026-12-15.
The command is the one the gate runs:
`uv run python scripts/validation/git_hook_policy.py pytest`. Each run started
from one whole-suite seed. The record is
`gate-latency-w8/selection-regression-result-unscoped.json`. Its `items_files`
field names the two files that hold the six item rows. The check against the
clean tree is in `gate-latency-w8/selection-regression-control-crosscheck.json`.

How a catch was judged: the reversed fix was applied, the command ran, and a
listed test of the item ran and failed.

| Item | Listed tests | Ran and failed | Also selected on the clean tree | Not selected |
|---|---|---|---|---|
| S1 | 5 | 5 | 0 | 0 |
| S2 | 5 | 5 | 0 | 0 |
| S3 | 4 | 4 | 0 | 0 |
| S4 | 2 | 2 | 1 | 0 |
| S5 | 5 | 5 | 0 | 0 |
| S6 | 5 | 3 | 0 | 2 |

Limits of this result:

- **The seed is a local build.** `testmon_seed.fetch_seed` found no unexpired
  artifact of a `main` push run for the current `uv.lock` and `pyproject.toml`.
  The seed was built at `5e67f010ab` with the environment of the CI seed job.
  The build exited 1, and CI uploads a seed only from a build that exits 0.
- **The clean tree selected 5,684 tests at `5e67f010ab` on 2026-12-15.** testmon reported
  `tests/test_safe_push_pr_branch.py` as changed against the seed, and the
  cause was not found. So "ran and failed" alone does not show that selection
  followed the reversed fix. The column "Also selected on the clean tree"
  answers that: each item has at least one listed failing test that the clean
  tree did not select.
- **S4.** One of its two listed tests also failed on the clean tree of the
  sample worktree, so it is not part of the verdict. The other listed test
  carries the catch.
- **S6.** Selection did not pick 2 of the 5 listed tests. The 3 it picked
  failed. All 5 fail in a direct run with the fix reversed
  (`direct_run_on_regression` in the sample).
- **Four tests failed in the seed build at `5e67f010ab` (2026-12-15).** Two were
  defects of this branch at that commit, fixed in `9d525bced7` and `ddb0aa20ae`
  (2026-12-15). The other two passed in the whole-suite run at `6cd7e635ad`
  (2026-12-15), which had no failure.
- **This branch changes no selection file.** This command prints nothing:

```text
git diff --stat 5e67f010ab..HEAD -- scripts/validation/git_hook_policy.py scripts/validation/testmon_seed.py scripts/validation/testmon_seed_build.py pyproject.toml uv.lock conftest.py tests/conftest.py lefthook.yml
```

An earlier run is in `gate-latency-w8/selection-regression-result.json`. It
ran the selection flags on the six sample test files only, with a seed that
held those files, and it also caught all six. Its one unscoped attempt stopped
at the 180 s budget, because that small seed made testmon select most of the
suite.

## The lever, and the options not taken

W8 changes one thing in the hook: the `pre-pr-validation` job passes
`--jobs 8`, so the pre-PR gates run in up to 8 worker processes. The loop
still reads the results in table order, so the rows, the verdict of each gate,
and the exit code are those of a run in one process.

The record of that is `gate-latency-w8/pre-pr-one-process-against-workers.json`.
It holds one hook-mode run of each kind on one clean tree, with the state and
the time of every gate in both runs:

| Run at `2cf07c690b` (2026-12-16) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 140.6 | 4.95 | 137 |
| 8 workers | 0 | 27.5 | 1.66 | 137 |

The two runs gave the same 137 rows in the same order at `2cf07c690b` on 2026-12-16.
Both had 126 passes, 8 skips and 3 advisory failures. The record names
the three advisory checks. Neither run had a blocking failure.
This is the `pre-pr-validation` job alone, not the whole hook. The paired runs
of the whole hook are the measure of the 120 s target.

No validator was retired, cached, or moved to CI only. Worker processes cut
this job by about 113 s with no check removed, so the three other levers were
not built. Each one costs something that worker processes do not:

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

## Worker count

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

`9855c58d7d` is a commit of `main` that this branch contains, and the cap test
names the same commit. Arm A of the second set, `2638cc2d8e` (2026-12-15), is a later commit of
`main`; `lefthook.yml` and `scripts/validation/pre_pr_sequence.py` do not
differ between the two. A count at `1e38b3c41e` on 2026-12-15 gave the same 137 and 77.
The same test fails on a lefthook job that has no name, and on an entry of a
`commands` or `scripts` map, because the count cannot see those.

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in `gate-latency-w8-stages.md` are the record of that cost.
