---
type: metrics
id: gate-latency-w8-results
title: Results of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---

# Results of the paired pre-push latency runs for workstream W8

The method is in `gate-latency-w8.md`. It was committed before any scored run.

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

| Run at `5a555bafcc` (2026-12-15) | Exit | Wall clock (s) | 1-minute load at start | Gate rows |
|---|---|---|---|---|
| One process | 0 | 142.1 | 4.69 | 137 |
| 8 workers | 0 | 28.3 | 10.35 | 137 |

The two runs gave the same 137 rows in the same order at `5a555bafcc` on 2026-12-15, and no gate differs in state.
The 8-worker run started directly after the one-process run, so its load at
start is the higher one. This is the `pre-pr-validation` job alone, not the whole hook. The paired runs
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

One process took 142.1 s in the same mode at `5a555bafcc` on 2026-12-15. From 8 to 16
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
differ between the two. A count at `5a555bafcc` on 2026-12-15 gave the same 137 and 77.
The same test fails on a lefthook job that has no name, and on an entry of a
`commands` or `scripts` map, because the count cannot see those.

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in this section are the record of that cost.
