---
type: metrics
id: gate-latency-w8
title: Paired pre-push latency, serial gates against 8 gate workers
created: 2026-12-15
status: draft
---
<!-- # taste-lint: ignore file-size, the registered method with its dated corrections; the run records cite its sections by name, so splitting breaks those references. -->

# Paired pre-push latency for workstream W8

Workstream W8 of the v0.7.0 gap closure asks for a pre-push p95 at or under
120 s over 20 runs, measured before and after on one machine. The change under
test is `pre_pr.py --jobs 8` in the pre-push `pre-pr-validation` job
(`scripts/validation/pre_pr_jobs.py`): the same gates, started in worker
processes and reported in sequence order. No gate is retired, cached, or moved.

The method below was committed before any scored run. The results are in
`gate-latency-w8-results.md`. They were added after the runs. Dated changes
to the method text came after that: the correction of 2026-12-17 in "The one
job left out", the note of 2026-12-18 in "What makes the numbers void", the
section "Arm B runs that fall back from the workers", added on 2026-12-18
before any run of the eighth set, and the two notes of 2026-12-20, in
"Method" and in that section. The original text stays beside each.
"Results" in this file means that file.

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

**Note, 2026-12-20.** The wait is at most 60 s from main commit `e7ca05ddba`
(2026-12-20): `pre_pr_headroom.HEADROOM_WAIT_SECONDS`. When every heavy-stage
slot is still busy at the end of the wait, the job exits 3. The earlier sets
ran with the 300 s wait. The eighth set runs both arms with the 60 s wait:
its arm A is a main commit that holds that change. A run that exits 3 for
this reason is a run that does not exit 0, and the rules of "Runs that do
not exit 0" apply to it in each arm.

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

**Correction, 2026-12-17.** The addition proposed above cannot estimate
a run of all 25 jobs. Each fixture selects a different subset, and the
0.73 s observation covers only one job on one arm. Keep the original
registration for the record. Use the elapsed time from the real push as
specified in "What makes the numbers void". Report it in the pull request
description so the measurement leaves the review marker intact.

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

### Arm B runs that fall back from the workers

An arm B run can exit 0 and still run gates in the caller. The summary JSON of
the run says so in `worker_pool` (`.project-toolkit/devops/SHIFT-LEFT.md`).
From the eighth set of runs, an arm B run is a run of the workers only when
its `PRE_PR_SUMMARY_JSON` file holds all three of these: `workers` equal to 8,
`gates_offered` above 0, and an empty `gates_run_in_caller`. A run that does
not hold all three stops the session, as a run that does not exit 0 does: it
is a defect to find, not a run to drop. Results list every such stop. The
earlier sets could not apply this rule: the measured commit of the seventh
set, `bd57d1fac5` (2026-12-17), writes no `worker_pool` key. Arm A is the
tree before this branch and writes no such key, so nothing is read there.

**Note, 2026-12-20.** Three additions, made before any run of the eighth set.

- The three conditions are read only for a run that exits 0. A run whose
  pool ran out of time can hold all three and still fail. The rule for a run
  that does not exit 0 stops the session first.
- The evidence is tracked. The session copies the `worker_pool` object of
  every arm B run into `gate-latency-w8/worker-pool-set8.json`: one entry
  per run, with the sample, the position of the run, whether the run was
  scored, and the hook exit code. Results cite that file.
- `worker_pool` holds no time. The caller's work before the first gate
  starts and the shutdown of the workers are inside the job time of the hook
  record, and in no gate row. A shutdown wait that reaches the pool time
  limit prints a note with its seconds on standard error.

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

**Note, 2026-12-18.** The correction of 2026-12-17 in "The one job left out"
moved that push time from Results to the pull request description. The
trigger of 120 s did not change.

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
