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

The arms are not equal in one way, and it works against arm B. The gates that
read the diff against `origin/main` see one changed file in arm A and the whole
W8 change plus that file in arm B, so they do more work in arm B.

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
and changes no gate.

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
  20 scored pairs. This is the sample the 120 s target is read against.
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
  average at the end of either run is above 32.0, two thirds of the CPUs. A run
  of arm B adds at most 8 to that figure by itself, so the rule cannot trip on
  the arm's own workers. Each discarded pair is replaced by a new pair at the
  end of the session and is listed in Results with its numbers.

### Runs that do not exit 0

The instrument marks a run of this hook `truncated` when the hook exits non-zero,
and leaves it out of p50 and p95.

- **Arm B.** A run that does not exit 0 stops the session. It is a defect to
  find, not a run to drop. Results list every such stop.
- **Arm A.** A serial run can pass the 240 s cap of `pre-pr-validation` on a
  loaded host and fail. Such a run is counted and reported. The table gives arm
  A both ways: complete runs only, and every run. Dropping it without a word
  would make arm A look faster than it was.

### What makes the numbers void

The measured tree is the commit named in Results. A later commit or a later
merge of `origin/main` voids the numbers when it changes `lefthook.yml`,
`pyproject.toml`, `uv.lock`, or a file under `scripts/validation/` or
`scripts/metrics/`. Then the runs are made again. Proof at the head of the pull
request is that this command prints nothing:

```text
git diff --stat <that commit>..HEAD -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

### Records

`gate-latency-w8/` holds one JSON file and one Markdown file per arm and
sample, written by the instrument's own `write_json` and `write_markdown` from
the merged runs, with every run and every job sample. The scratch path in each
recorded command is replaced with `<scratch>`. Older records in
`.project-toolkit/metrics/` are not changed.

`gate-latency-w8/selection-regression-sample.json` is the frozen regression
sample for affected-test selection. It was committed before this method.
