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

The third set is historical. The changes to worker deadlines, output and
fetch diagnostics require a new set under the registered method. The
0.73 s probe in the method does not estimate a full push. The Python
fixture ran 21 jobs. Job coverage depends on the changed paths. Adding
the time for one job cannot recover a measurement of all 25 jobs.

## Paired runs of the pre-push hook

The third set met the 120 s target. On 2026-12-17 UTC, the p95 across
20 warm Python pairs fell from 167.3 s to 56.5 s. Both arms excluded
`push-ref-policy` as registered. The sample measures the other hook jobs
on the fixture branches. The real push must run every job.

Arm A used `90008e0fa2` and arm B used `dcbacc2a4b` on 2026-12-17 UTC.
Both ran on one 48-CPU Linux host with Python 3.14.8. Each report names
the fixture commit on top of its arm. The histories of the two superseded
sets and the replacement registration are in `gate-latency-w8-set-2.md`.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 20 | 165.2 | 167.3 | 163.2 | 169.6 | 167.3 | 169.6 |
| `python`, warm | B, after | 20 | 20 | 55.0 | 56.5 | 54.3 | 58.2 | 56.5 | 58.2 |
| `python`, cold | A, before | 3 | 3 | 166.0 | not given | 163.6 | 166.7 | not given | 166.7 |
| `python`, cold | B, after | 3 | 3 | 55.6 | not given | 54.5 | 55.9 | not given | 55.9 |
| `markdown`, warm | A, before | 5 | 5 | 146.3 | not given | 144.7 | 154.3 | not given | 154.3 |
| `markdown`, warm | B, after | 5 | 5 | 53.9 | not given | 52.8 | 61.9 | not given | 61.9 |
| `workflows`, warm | A, before | 5 | 5 | 190.6 | not given | 190.3 | 195.1 | not given | 195.1 |
| `workflows`, warm | B, after | 5 | 5 | 81.4 | not given | 81.2 | 82.3 | not given | 82.3 |

The nearest-rank p95 is the second largest of the 20 warm Python runs.
The smaller samples support medians and ranges only. All 66 scored runs
and six warm-ups on 2026-12-17 exited 0, with no tree changes or discarded
pairs. Combining the single-run reports changed no run status. The
instrument records CLI exclusions. The common exclusion here came from
the environment variable `LEFTHOOK_EXCLUDE`, as the method specifies.

- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `dcbacc2a4b` (2026-12-17). `push-ref-policy`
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

The 2026-12-17 load record includes both arms of each warm-up and scored
pair. The table covers scored runs. No run ended above the limit of 32.

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 3.71, 6.72, 12.82 | 1, 2, 4 | 9.87 | 15 |
| `python`, warm | B, after | 20 | 1.69, 3.77, 9.87 | 1, 2, 11 | 16.01 | 0 |
| `python`, cold | A, before | 3 | 4.11, 5.06, 7.61 | 1, 2, 3 | 4.32 | 0 |
| `python`, cold | B, after | 3 | 1.87, 3.54, 4.32 | 1, 2, 2 | 6.68 | 0 |
| `markdown`, warm | A, before | 5 | 4.27, 5.45, 9.87 | 1, 2, 3 | 4.68 | 0 |
| `markdown`, warm | B, after | 5 | 1.48, 3.14, 4.47 | 1, 2, 3 | 5.99 | 0 |
| `workflows`, warm | A, before | 5 | 2.75, 4.15, 6.71 | 1, 2, 3 | 3.79 | 0 |
| `workflows`, warm | B, after | 5 | 1.29, 1.68, 3.79 | 1, 1, 2 | 6.71 | 0 |

### The measured commit and later changes

On 2026-12-17 UTC the remote base advanced during the measurement.
The fixture commits stayed fixed. The merges of `90008e0fa2..8598533ae6`
on 2026-12-17 UTC changed `pyproject.toml` and `uv.lock` on the method's
list, updating Semgrep. The merged tree also includes changes to the
Claude smoke fixture, plugin scanner dependencies, scanner action pin,
scanner lock test and ADR-127 records.
The full push tests the merged tree. If that push exceeds 120 s, the
method requires a new measurement of arm B.

To check for later changes outside merges, run the following command.
The result at `a8943fd04d` on 2026-12-17 UTC was empty.

```text
git log --oneline --first-parent --no-merges dcbacc2a4b..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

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
- **Scope of the selection proof.** The selection scripts, hook and test
  configuration did not change between the sample and the measured arm.
  The two dependency files changed on main. This sample gives evidence
  for the recorded seed only. To check the selection code, run the
  following command. It printed no paths on 2026-12-17.

```text
git diff --stat 5e67f010ab..dcbacc2a4b -- scripts/validation/git_hook_policy.py scripts/validation/testmon_seed.py scripts/validation/testmon_seed_build.py conftest.py tests/conftest.py lefthook.yml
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

| Run at `44196bb78a` (2026-12-17) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 137.9 | 1.53 | 137 |
| 8 workers | 0 | 27.0 | 1.47 | 137 |

Both runs on 2026-12-17 returned the same 137 gate names in the same
order with identical states, reasons and finding counts. Each had 126
passes, eight skips and three advisory failures. The temporary worktree
check examined 2,831 entries in one process and 2,833 with workers.
The check reads the live temporary directory. Neither run had a blocking
failure. This comparison times only the pre-PR job. The paired hook
runs above determine the 120 s result.

The workers saved 110.9 s in this comparison. All validators kept their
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
names the same commit. Arm A of the third set, `90008e0fa2` (2026-12-17), is a later commit of
`main`; `lefthook.yml` and `scripts/validation/pre_pr_sequence.py` do not
differ between the two. A count at `1e38b3c41e` on 2026-12-15 gave the same 137 and 77.
The same test fails on a lefthook job that has no name, and on an entry of a
`commands` or `scripts` map, because the count cannot see those.

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in `gate-latency-w8-stages.md` are the record of that cost.
