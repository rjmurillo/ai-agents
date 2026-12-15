---
type: metrics
id: gate-latency-w8
title: Paired pre-push latency, serial gates against 8 gate workers
created: 2026-12-15
status: draft
---

# Paired pre-push latency for workstream W8

Workstream W8 of the v0.7.0 gap closure asks for a pre-push p95 at or under
120 s over 20 runs, measured before and after on one machine. The change under
test is `pre_pr.py --jobs 8` in the pre-push `pre-pr-validation` job
(`scripts/validation/pre_pr_jobs.py`): the same gates, started in worker
processes and reported in sequence order. No gate is retired, cached, or moved.

This file has two parts. The method below was committed before any scored run.
The results were added after the runs, with no change to the method text.

## Method

Every figure comes from `scripts/metrics/gate_latency.py` running the pre-push
hook as one `lefthook run pre-push`, never with `--job`. One job of 25 is left
out in both arms, `push-ref-policy`; the section "The one job left out" gives
the reason and its measured time. The run status rule, the percentile method,
and the record format are the instrument's own.

### Arms

Two arms, each in a worktree of its own with its own `uv sync --frozen` and
`npm ci`. Neither is ever pushed.

| Arm | Code | Worktree branch per class |
|---|---|---|
| A, before | `origin/main` at `b22a41ed3ae7e199156b569865e7cb9c75dcc16e` (2026-12-15) | `w8/base-<class>` |
| B, after | this branch at the commit named in Results, with that `origin/main` merged in | `w8/head-<class>` |

Each class gets one fixture commit on top of its arm that edits only that
class's file. The hook then sees a real change through `--file` and through the
pushed range.

| Class | File | Edit |
|---|---|---|
| `python` | `scripts/ci/lefthook_budget_model.py` | one trailing comment line |
| `markdown` | `README.md` | the last line gains three words |
| `workflows` | `.github/workflows/pytest.yml` | one trailing comment line |

The arms are not equal in one way. The gates that read the diff against
`origin/main` see one changed file in arm A and the whole W8 change plus that
file in arm B, so they have more to read in arm B. The direction follows from
how those gates work and is against arm B. Its size is not measured apart; the
gate table in Results shows it gate by gate.

This host has 48 CPUs. `--jobs 8` is held to the CPU count, so a host with
fewer than 8 CPUs runs fewer workers, and these figures do not describe it.

### One run

The command that stands for a push, run inside the arm's worktree:

```text
LEFTHOOK_EXCLUDE=push-ref-policy PRE_PR_SUMMARY_JSON=<scratch>/<run>-gates.json \
uv run --frozen python scripts/metrics/gate_latency.py --hook pre-push \
  --change-class <class> --repetitions 1 \
  --hook-arg origin --hook-arg https://github.com/rjmurillo/ai-agents.git \
  --stdin-ref-line "refs/heads/<branch> <fixture sha> refs/heads/<branch> 0000000000000000000000000000000000000000" \
  --json <scratch>/<run>.json --markdown <scratch>/<run>.md
```

That is a first push of a new branch. Nothing reaches the network through
`git push`: the instrument runs the hook, not the push.

`PRE_PR_SUMMARY_JSON` is set for the run in both arms, so `pre_pr.py` writes
its summary with the run time of each gate. That costs one small file per run
and changes no gate. In arm B the gates overlap, so their times do not add up
to the time of the job: a gate's time there is its own run in its worker, and
it can be longer than in arm A because other gates use the CPUs at the same
time. The time of a job and of the hook comes from the hook record alone.

Every other job runs as it ships. The host headroom wait of `pre-pr-validation`
(`scripts/validation/host_headroom.py`: up to 300 s for a free heavy-stage slot
and for CPU pressure to fall) is inside the measured time in both arms, because
a developer on this host pays it too.

### The one job left out

`push-ref-policy` (`git_hook_policy.py pre-push`) cannot pass on the fixture
commit of arm B, so both arms run without it. The job scans the pushed range
for security-critical files. This branch changes `lefthook.yml`, which is one,
and the job then needs the pushed commit to be a review marker, an empty commit
that `/review` writes when it passes. A fixture commit changes a file, so it is
never a marker. The job stopped the first arm B probe after 1.5 s with:

```text
CRITICAL change without a security review marker: b2bd6d0a9caf changes files; a marker is an empty commit
```

A marker written for a fixture commit would record a review that did not run,
so none was written. The job is left out in arm A too, to keep the arms equal.
In the arm A probe, where its range holds no such file, it passed in 0.73 s of a
172.4 s hook. Add that to a figure of either arm for the hook with all 25 jobs.

The exclusion applies only to these measured runs. The real `git push` of this
branch runs every job, with a review marker at the branch head. Results give
that push's hook time as one more data point.

### Order, count, and percentiles

- **Order.** A B A B: one run of arm A, then one run of arm B, one hook at a
  time, in one session. One call of the instrument per run, because the arms
  alternate.
- **Warm sample, `python`.** One pair first, not scored, to warm each arm. Then
  20 scored pairs. This is the sample the 120 s target is read against. If the
  arm B p95 is above 120 s, the target is not met and Results says so. No run
  is made again to get a better sample.
- **Cold sample, `python`.** 3 pairs. Before each run the arm's `.mypy_cache`,
  `.ruff_cache`, and `.pytest_cache` are moved out of the worktree. The user's
  own caches (`uv`, semgrep rules, the heavy-stage slots) and the operating
  system's file cache stay, because other work on this host shares them. So
  "cold" means the first push from a new checkout whose environment is
  installed, not a first push on a new machine.
- **Other classes.** `markdown` and `workflows`: 1 pair not scored, then 5
  scored pairs each, warm. With 5 runs the table gives the median, the minimum,
  and the maximum, and no p95.
- **Percentiles.** Nearest rank, the instrument's `_nearest_rank_percentile`:
  the value at position `ceil(p / 100 * n)` of the sorted sample. With 20 runs
  p95 is the 19th value, so it is the second largest run, and one slow run more
  or less moves it. It is an order statistic of this sample, not an estimate of
  a tail.
- **Which state a developer meets.** Warm. A push comes after commits, and the
  pre-commit hook already ran the same tools on the same tree.

### Load

Other agent threads share this host (48 CPUs), so the load is recorded and a
rule decides which runs count. The rule was written before the runs and reads
no run time.

- **Recorded at the start of each run:** the 1-minute, 5-minute, and 15-minute
  load averages, the count of running tasks and of all tasks (the fourth field
  of `/proc/loadavg`), and the 10-second CPU pressure figure of
  `/proc/pressure/cpu`. The same at the end of each run. The instrument also
  records its own `load_before` and `load_after`.
- **Start rule.** A run starts only when the 1-minute load average is at or
  under 16.0, one third of the CPUs. The session waits for that, 15 s at a
  time. After 1800 s of waiting the session stops.
- **Discard rule.** A pair is discarded, both runs, when the 1-minute load
  average at the end of either run is above 32.0, two thirds of the CPUs. Each
  discarded pair is replaced by a new pair at the end of the session and is
  listed in Results with its numbers.
- **The rule can trip on the run itself.** The figure at the end of a run
  holds the load the run made: in arm B the 8 gate workers, the processes
  those gates start, and the other jobs of the hook. So a heavy run of arm B
  can discard its own pair, and that run may be a slow one. To keep the rule
  from helping arm B, Results gives p50 and p95 two ways for each arm: over the
  kept pairs, and over every scored run with the discarded pairs put back. The
  120 s target is read against the larger of the two arm B p95 figures.

### Runs that do not exit 0

The instrument marks a run of this hook `truncated` when the hook exits non-zero,
and leaves it out of p50 and p95.

- **Arm B.** A run that does not exit 0 stops the session. It is a defect to
  find, not a run to drop. Results list every such stop.
- **Arm A.** A serial run can pass the `timeout: 9m` of the
  `pre-pr-validation` job on a loaded host, headroom wait included, and fail.
  Such a run is counted and reported: the every-run figures of the two-way
  table hold it, and the complete-run figures do not. Dropping it without a
  word would make arm A look faster than it was.

### Merge of the runs

Each run is one call of the instrument with `--repetitions 1`, because the
arms alternate. So each call writes a report that holds one run, and the
instrument has no command that joins reports. A script in the scratch directory
of the measuring session joins them. It has no statistics of its own. For one
arm and one sample it does this:

1. It reads the one-run reports in run order. It keeps the run of each kept
   pair as the instrument wrote it: exit code, wall clock, load, and every job
   sample. The repetition number becomes the position in the sample.
2. It gives each run its status again with the instrument's
   `_classify_run_status` over the merged sample, as one call with 20
   repetitions does. A run whose status changes in this step is listed in
   Results.
3. It builds one report with the instrument's `_build_summaries` and
   `_count_by_status`, so p50 and p95 are `_nearest_rank_percentile` over the
   complete runs. It writes the report with `write_json` and `write_markdown`.
4. For the every-run figures it applies `_nearest_rank_percentile` to the wall
   clock of every scored run of the arm: complete or not, discarded pairs put
   back.

The per-gate table in Results is the median of each gate's time over the kept
runs, read from the `PRE_PR_SUMMARY_JSON` file of each run.

### What makes the numbers void

The measured tree is the commit named in Results. A later commit of this
branch voids the numbers when it changes `lefthook.yml`, `pyproject.toml`,
`uv.lock`, or a file under `scripts/validation/` or `scripts/metrics/`. Then
the runs are made again. That list is the hook, its environment, the gate
runner, and the instrument. It is not every file a gate reads: a commit that
changes other gate inputs can move a gate's time, and the numbers stay the
record of the measured commit. Proof at the head of the pull request is that
this command prints nothing:

```text
git log --oneline --first-parent --no-merges <that commit>..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

A merge of `origin/main` after the measured commit does not void the numbers.
A push needs `origin/main` merged in first, and one set of runs takes about
2 hours. `git log origin/main` over that list showed a commit on each of the
8 calendar days to 2026-12-15. So a rule that such a merge voids the numbers
would not end: each new set of runs would be followed by one more merge. For
the merged tree the record is this:

- Results names the range of `origin/main` merged after the measured commit,
  and the files on the list that the range changed.
- The push of the pull request head runs the whole hook on the merged tree,
  every job included. Results gives the time lefthook reports for that push.
- If that time is above 120 s, arm B is measured again at the merged head.

This section replaced an earlier rule, under which a merge of `origin/main`
that changed the list also voided the numbers. The change was made on
2026-12-15, after two unscored probe pairs and before the first scored run.

### Records

`gate-latency-w8/` holds one JSON file and one Markdown file per arm and
sample, written by the instrument's own `write_json` and `write_markdown` from
the merged runs, with every run and every job sample. The scratch path in each
recorded command is replaced with `<scratch>`. Older records in
`.project-toolkit/metrics/` are not changed.

### The regression sample

`gate-latency-w8/selection-regression-sample.json` is the frozen regression
sample for affected-test selection. It was committed before this method.

This checkout held no such sample on 2026-12-15: no tracked file has
`regression-sample`, `selection-sample`, or `known-regress` in its name, and
the one other file with the words "regression sample" is ADR-067, about pull
request descriptions. So the sample was built for W8. Its six items are `fix`
commits from 2026-10-30 to 2026-11-28, picked by hand from `git log`. Each
changed one Python source file, and its listed tests fail with the fix
reversed and pass on the clean tree (`direct_run_on_regression`,
`direct_run_on_clean`). One item, S5, reaches its source through a subprocess.
The items were not drawn at random, and none was picked because selection was
expected to miss it. So a result on this sample shows whether selection
catches these six regressions. It is not an estimate of how often selection
misses.

## Results

### Affected-test selection on the regression sample

Selection caught 6 of 6 sample items with the unscoped command, at commit `5e67f010ab` on 2026-12-15.
The command is the one the gate runs:
`uv run python scripts/validation/git_hook_policy.py pytest`. Each run started
from one whole-suite seed. The record is
`gate-latency-w8/selection-regression-result-unscoped.json`.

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

### The lever, and the options not taken

W8 changes one thing in the hook: the `pre-pr-validation` job passes
`--jobs 8`, so the pre-PR gates run in up to 8 worker processes. The loop
still reads the results in table order, so the printed rows, the verdict of
each gate, and the exit code are those of a run in one process. A hook-mode run of each kind gave the same 137 rows in the same order, with no verdict that differs, at `6cd7e635ad` on 2026-12-15.
Both exited 0.

No validator was retired, cached, or moved to CI only. Two unscored probe
pairs on 2026-12-15 gave 172.4 s and 170.6 s for arm A, and 57.3 s and 54.2 s
for arm B. With arm B under the 120 s target, the three other levers were not
built. Each one costs something that worker processes do not:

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

### Worker count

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

One process took 140.3 s in the same mode at `6cd7e635ad` on 2026-12-15. From 8 to 16
workers the run gains about 5 s and holds twice the processes on a host that
other work shares, so the hook passes 8. `pre_pr_jobs.requested_jobs` holds
the count to the CPUs of the host.

### Validator count and its cap

`tests/validation/test_validator_count_cap.py` fails when a count passes its
cap. It runs in the CI check `Run Python Tests`.

| Count | How it is taken | Measured | Cap |
|---|---|---|---|
| Pre-PR gates | Rows of `pre_pr_sequence._SEQUENCE`, the `Total Validations` figure that `pre_pr.py` prints | 137 at `5c18e32cf5` (2026-12-15) | 137 |
| lefthook jobs | Every named job in `lefthook.yml`, in every hook and at every group depth | 77 at `5c18e32cf5` (2026-12-15) | 77 |

Each cap equals the measured count, so a new validator fails the test until
one is removed or merged, or the cap is raised in the same change with its
reason. The cap is a ratchet. It does not say that 137 or 77 is the right
size, and it does not see a validator swapped for a slower one. The per-stage
tables in this section are the record of that cost.
