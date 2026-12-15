---
type: metrics
id: gate-latency-w8-results
title: Results of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: measured
---

# Results of the paired pre-push latency runs for workstream W8

The method is in `gate-latency-w8.md`. It was committed before any scored run.

## Paired runs of the whole pre-push hook

The target is met. Over the 20 kept pairs of the warm `python` sample at `6f3fa5007e` on 2026-12-15, the arm B p95 is 63.8 s, and it is 71.9 s over every scored run, against a target of 120 s.

Arm A is `origin/main` at `b22a41ed3a`. Arm B is this branch at `6f3fa5007e`,
which holds that commit of `origin/main`. Every run was made on 2026-12-15 in
one session on one host, in the order A B A B. The times are the wall clock of
the whole hook.

| Sample | Arm | Scored runs | Kept | p50 (s) | p95 (s) | Min (s) | Max (s) | Every-run p95 (s) | Every-run max (s) |
|---|---|---|---|---|---|---|---|---|---|
| `python`, warm | A, before | 21 | 20 | 170.2 | 179.1 | 167.2 | 185.7 | 179.1 | 185.7 |
| `python`, warm | B, after | 21 | 20 | 55.7 | 63.8 | 54.7 | 71.9 | 71.9 | 73.9 |
| `python`, cold | A, before | 3 | 3 | 168.7 | not given | 167.0 | 170.6 | not given | 170.6 |
| `python`, cold | B, after | 3 | 3 | 54.9 | not given | 54.9 | 56.0 | not given | 56.0 |
| `markdown`, warm | A, before | 5 | 5 | 148.9 | not given | 148.6 | 161.1 | not given | 161.1 |
| `markdown`, warm | B, after | 5 | 5 | 54.6 | not given | 53.1 | 64.0 | not given | 64.0 |
| `workflows`, warm | A, before | 5 | 5 | 196.3 | not given | 195.1 | 199.9 | not given | 199.9 |
| `workflows`, warm | B, after | 5 | 5 | 83.2 | not given | 81.5 | 85.5 | not given | 85.5 |

How to read the table:

- **Kept and every-run.** The kept figures are over the pairs that the load
  rule kept. The every-run figures are over every scored run, with the
  discarded pair put back. The target is read against the larger arm B p95,
  which is 71.9 s.
- **p95.** Nearest rank. With 20 runs it is the 19th value, the second largest
  run, so it is close to the maximum and one run moves it. The largest arm B
  run of this sample took 73.9 s.
- **Small samples.** The cold sample has 3 pairs and the other classes have 5
  pairs each, so the table gives no p95 for them.
- **Discarded pair.** Pair 6 of the warm `python` sample. The 1-minute load at
  the end of its arm B run was 32.68, above the 32.0 of the rule. Its runs
  took 174.8 s in arm A and 73.9 s in arm B. Pair 21 replaced it. No other
  pair was discarded.
- **Exit codes.** All 68 scored runs of 2026-12-15 exited 0, and the instrument marked each one `complete`.
  No status changed in the merge, and no session stopped. The method says
  `truncated` for a run that does not exit 0; the instrument also has the
  status `timeout` for a run that passes its own time limit. Neither status is
  in these records.
- **Cold against warm.** The cold runs were not slower: at p50, 168.7 s
  against 170.2 s in arm A and 54.9 s against 55.7 s in arm B. The three
  caches that a cold run moves away save little in this hook. A developer
  meets the warm state on a normal push, as the method says.
- **Jobs.** The pre-push hook has 25 named jobs in `lefthook.yml` at `6f3fa5007e` (2026-12-15). `push-ref-policy`
  is left out in both arms; it took 0.73 s in the arm A probe, so add that
  for the hook with every job. Three more jobs did not start in the `python`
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
rule, the status, and the wall clock. This table sums up the scored runs of 2026-12-15:

| Sample | Arm | Runs | Load at start: min, median, max | Running tasks at start: min, median, max | Load at end: max | Seconds waited for the start rule: total |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 21 | 4.82, 10.92, 15.04 | 1, 3, 8 | 15.58 | 240 |
| `python`, warm | B, after | 21 | 2.04, 5.78, 15.58 | 1, 3, 26 | 32.68 | 0 |
| `python`, cold | A, before | 3 | 3.88, 9.76, 11.15 | 2, 2, 2 | 2.78 | 0 |
| `python`, cold | B, after | 3 | 1.50, 2.05, 2.78 | 1, 2, 3 | 11.15 | 0 |
| `markdown`, warm | A, before | 5 | 4.84, 10.08, 15.16 | 1, 2, 6 | 9.14 | 30 |
| `markdown`, warm | B, after | 5 | 2.58, 3.35, 9.14 | 2, 6, 14 | 17.60 | 0 |
| `workflows`, warm | A, before | 5 | 3.22, 11.21, 13.87 | 1, 2, 14 | 8.42 | 0 |
| `workflows`, warm | B, after | 5 | 3.00, 4.25, 8.42 | 1, 3, 8 | 14.15 | 0 |

Arm B started at a lower load than arm A in every sample. An arm B run starts
when a run of arm A ends, and that run has one gate process. An arm A run
starts when a run of arm B ends, and that run has 8 gate workers. The method
fixed the order A B A B, and the load rule does not remove this difference. In the
warm `python` sample the runs that started above a load of 10.0 were not
slower by much: 11 runs of arm A with a median of 172.6 s against 170.1 s for
the other 10, and 5 runs of arm B with a median of 56.9 s against 55.6 s for
the other 16.

### The measured commit, and what came after it

The measured commit is `6f3fa5007e` (2026-12-15). No later commit of this branch changes the
hook, its environment, the gate runner, or the instrument. This command
prints nothing at the head of the pull request:

```text
git log --oneline --first-parent --no-merges 6f3fa5007e..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

`origin/main` was merged after the runs: the range `b22a41ed3a..2638cc2d8e` on 2026-12-15, which holds 2 commits.
On the list of the method it changes `pyproject.toml` and these files under
`scripts/validation/`: `check_host_tier_matrix.py`, `cli_smoke_paths.py`,
`host_tier_matrix_expressions.py`, `host_tier_matrix_inputs.py`,
`host_tier_matrix_legs.py`, `host_tier_matrix_result.py`,
`run_workflow_local_test.py`, and `smoke_result.py`. It changes no row of
`pre_pr_sequence._SEQUENCE` and no line of `lefthook.yml`.

### Two departures from the method

- **Layout of the JSON reports.** The method says that the instrument's
  `write_json` writes the reports. It does, and each file is then laid out
  again with one run and one summary per line. `write_json` gives each job
  sample eight lines, and the file-size check of the review fails a data file
  above 500 lines. The layout step stops when the new file does not load to
  the same value, so no value differs.
- **The time of the real push.** The method says that Results gives the time
  lefthook reports for the push of the pull request head. That time is in the
  pull request description and not in this file. The push needs the review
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

| Run at `1e38b3c41e` (2026-12-15) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 141.7 | 8.93 | 137 |
| 8 workers | 0 | 28.1 | 5.64 | 137 |

The two runs gave the same 137 rows in the same order at `1e38b3c41e` on 2026-12-15, and no gate differs in state.
This is the `pre-pr-validation` job alone, not the whole hook. The paired runs
of the whole hook are the measure of the 120 s target.

No validator was retired, cached, or moved to CI only. Worker processes cut
this job by about 114 s with no check removed, so the three other levers were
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
names the same commit. Arm A of the method, `b22a41ed3a`, is a later commit of
`main`; `lefthook.yml` and `scripts/validation/pre_pr_sequence.py` do not
differ between the two. A count at `1e38b3c41e` on 2026-12-15 gave the same 137 and 77.
The same test fails on a lefthook job that has no name, and on an entry of a
`commands` or `scripts` map, because the count cannot see those.

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in `gate-latency-w8-stages.md` are the record of that cost.
