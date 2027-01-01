---
id: ADR-134
status: accepted
date: 2027-01-01
decision-makers: []
supersedes: []
superseded-by: null
explainer: null
implemented: true
review-by: 2027-01-31
---
<!-- # taste-lint: ignore file-size, one accepted decision record with its dated amendment; the debate logs and the claims ledger cite its items by number, so splitting breaks those references. -->

# ADR-134: The Pre-Push Gate Runner Starts Its Gates in Worker Processes

## Status

Accepted. The `adr-review` panel of six seats reached consensus on this text
in round 2 on 2026-12-20, and the review set this status. No person is named
as decision maker, and the owner can reopen the record with a new review. The
debate log, `.project-toolkit/critique/ADR-134-debate-log.md`, holds each vote
and each dissent.

The record was accepted on 2026-12-20. Each later change has its own review,
`.project-toolkit/critique/ADR-134-debate-log-N.md`. For the 500-line cap, the
amendments of 2026-12-21 to 2026-12-24 are short here and name the full text.

| Date | Change | Decision items | Log N |
|---|---|---|---|
| 2026-12-21 | History of the void timing sets, and two runs with the CPUs limited. Two passages and the first Negative line were corrected on 2026-12-23 | none | 2, then 3 |
| 2026-12-23 | Timing set 8 and a third comparison of one process against workers | none | 4, then 5 |
| 2026-12-24 | Set 8 is void. Timing set 9 and a fourth comparison | none | 6, then 8 |
| 2026-12-24 | The full text of the amendments of 2026-12-21 and 2026-12-23 moved, unchanged | none | 7, then 8 |
| 2026-12-26 | Sets 9 and 10 are void. Timing set 11 and two comparisons. A probe met re-evaluation trigger 1. The full text of the amendment of set 9 moved, unchanged | 1 and 4, one stated exception each | 9 |
| 2027-01-01 | The time limit of the workers grows with the host load | 4 | 10 |

This record had the number ADR-133 until 2026-12-26. `origin/main` gave that
number to another record on 2026-12-25, so this one took the next free number.

## Context

The pre-push hook runs `scripts/validation/pre_pr.py` as the job
`pre-pr-validation` in `lefthook.yml`. Until this change the runner called its
gates one after another in one process, so the job time was the sum of the gate
times. That job was the largest part of a push: 80% or more of the summed job
times of the serial arm in each sample of
`.project-toolkit/metrics/gate-latency-w8-stages.md` (2026-12-18).

Workstream W8 of the v0.7.0 gap closure asks for a pre-push p95 at or under
120 s over 20 runs (`.project-toolkit/metrics/gate-latency-w8.md`). That figure
is a goal of the workstream. The pre-push target of ADR-104 stays "300s per
push", and this record does not amend ADR-104.

Two comparisons of the job exist, each one run per mode on one host with 48
CPUs:

| Commit | One process (s) | 8 workers (s) | 1-minute load at start | Source |
|---|---|---|---|---|
| `bd57d1fac5` (2026-12-17) | 139.8 | 27.2 | 10.43 and 2.09 | `.project-toolkit/metrics/gate-latency-w8-proofs.md` |
| `aed1e67cad` (2026-12-20) | 223.5 | 33.0 | 22.88 and 21.59 | `.project-toolkit/metrics/gate-latency-w8/validation-aed1e67cad.json` |

Neither pair is a controlled comparison. The load differs inside the first
pair. In the second pair the one-process run started with 23 running tasks and
the run with workers with 11. The paired method owns the p50 and p95 of the
hook, and its results are in
`.project-toolkit/metrics/gate-latency-w8-results.md`; this record states no
p95. No run exists on a host with fewer than 8 CPUs (see the amendment of
2026-12-21 for runs with the CPUs limited).

Two records bind this area, and neither says how one job runs its gates:

- ADR-104 places each check in a tier and sets the pre-push target. It moves
  gates between tiers. It does not say that a job runs its gates one at a
  time.
- ADR-086 Decision item 2 says "Lefthook owns job scheduling, filters, groups
  and order" and "outer job timeouts". Its scope is hook jobs. Item 7 keeps
  repository policy in Python. The order of the gates inside one job was
  repository Python before this record, and it stays repository Python.

A pool of processes inside one job is a new concurrency model that the
repository owns. It adds a time limit, signal handling, a lock that every
worktree of a clone shares, and one way to fail that the serial run does not
have. A decision of that size needs a record.

This record follows the code. The change that adds the pool also adds this
record, after a review of that change asked for it. The review date of this
record is 2027-01-31.

## Decision Drivers

In order of weight:

1. A run with workers gives the verdict of the serial run.
2. A run of the workers that cannot finish reports a failure before Lefthook
   kills the job.
3. The wall clock of the pre-push job.
4. The amount of code to keep correct.

## Decision

`pre_pr.py --jobs N` starts its gates in worker processes and reads the
results in sequence order. The pre-push job passes `--jobs 8`. The runner
never starts more workers than the host has CPUs.

1. **Same gates, same verdict.** No gate is retired, cached, or moved. The
   caller reads each result at the gate's place in the sequence, so the
   recorded outcomes, their order, the counters, and the exit code equal those
   of the serial run, unless the pool deadline passes (item 4) or a refresh
   first times out inside the pool (last bullet below).
   `tests/validation/test_pre_pr_jobs_equivalence.py` compares the two runs on
   those and on both output streams. Six differences are known:
   - The summary JSON gains a `worker_pool` object.
   - A worker holds what a gate's child process writes to the inherited
     descriptor, and the serial run does not.
   - When the caller's base-ref query fails and a later one in a worker
     succeeds, each such worker prints the `[base-ref] selected` note, where
     the serial run prints it once.
   - Each worker points `PYTEST_DEBUG_TEMPROOT` at a directory of the pool
     (`pre_pr_pool_stop`), so pytest runs inside a gate write there.
   - A gate that reads live state outside the tree can count differently. In
     the runs of 2026-12-18 UTC at `bd57d1fac5` the temporary worktree check
     examined 3,138 entries in one process and 3,141 with workers, with the
     same verdict.
   - A refresh timeout first met after the pool started is remembered only in
     the process that met it. Another process can ask the remote again and pass
     a gate that the serial run blocks (amendment of 2026-12-26).
2. **The invariant.** No gate that starts in a worker changes a tracked file
   or a file that another gate takes as input. The shared caches and the
   writes behind a lock are the stated exceptions:
   `.project-toolkit/metrics/gate-latency-w8-shared-writes.md` lists each
   shared path with the lock or the atomic write that guards it. A trace and a
   static search found those paths; the trace files are not in the repository.
   Three guards hold the invariant:
   - A run without `SKIP_AUTOFIX=1` stays serial, because autofix rewrites
     files (`pre_pr_jobs.requested_jobs`).
   - A run in which a gate named in `pre_pr_jobs.REWRITES_THE_TREE` will run
     stays serial.
   - `tests/validation/test_pre_pr_jobs_writers.py` fails when a gate module
     gains a command word that writes and that the test does not list.

   The guards have a stated gap: a script that a gate starts and that writes
   the tree with no such command word is outside what the test sees.
3. **No gate is lost.** A gate with no result from its worker runs in the
   caller, or fails at the deadline (item 4). Before the run in the caller,
   the caller stops the gate children that the lost worker recorded
   (`pre_pr_pool_children`).
4. **One time limit for the workers.** One deadline of 210 s
   (`pre_pr_pool_deadline.POOL_SECONDS`) covers worker startup, every wait for
   a worker result, and shutdown. In the hook on a busy host it grows once, to
   at most 420 s. The clock starts when the pool opens, after the slot wait.
   - Where 210 s comes from: the job declares a run budget of 240 s
     (`PRE_PR_OUTER_CAP_SECONDS` in `lefthook.yml`; ADR-104 says the job
     "carries its own 240s cap"). The base is that budget less 30 s for
     cleanup and the report.
   - When it grows: the 210 s run out while a gate has no result, in the
     pre-push hook on a host. The runner then reads the 1-minute load once and
     multiplies the 210 s by the load per CPU, by at least 1 and at most 2
     (`pre_pr_headroom.MAX_LOAD_FACTOR`). A note gives the load and the limit.
     Worker startup never grows it, and a load that cannot be read leaves it at
     210 s. Direct runs, CI and detected containers keep 210 s.
   - Where the factor 2 comes from: Lefthook's own timeout for the job is 20
     minutes (1200 s), and the slot wait takes at most 720 s of it. Of the
     480 s left, 420 s for the pool leaves 60 s for launch, the report and a
     late rerun. This exceeds the declared 240 s, which on a host only the
     generated-staleness gate reads, and the hook leaves that gate to CI.
   - A run with workers can still fail where Lefthook allows more time: a gate
     with no result at the limit fails, and the serial run would wait for it.
   - ADR-086 Decision item 9 gives each Python subprocess invocation "an
     inner timeout shorter than Lefthook's outer job timeout". The pool is not
     one such invocation; the deadline applies the same intent to the pool as
     a whole. `tests/validation/test_pre_pr_pool_lost.py` checks it against
     both budgets.
   - A gate that is still without a result at the deadline fails validation
     and never starts again in the caller. Each start of a gate also has an
     alarm of at most 30 s (`START_SECONDS`). A shutdown that passes the
     deadline fails the run only when a gate is still unfinished; otherwise
     the workers are stopped and a note gives the wait. One case differs: a
     late read after a spent drain can give a false FAIL row (amendment of
     2026-12-26).
   - The limit does not cover a gate that runs in the caller after a lost
     worker or a refused start. That gate has no pool limit, as in the serial
     run, which has no such limit at all.
   - The limit exists because `lefthook.yml` is "the outer kill boundary for
     the whole job" (ADR-086), and a run that Lefthook kills reports nothing.
5. **One fetch at a time, and the lock fails open.** Worker-mode base fetches
   share one lock per clone (`base_fetch_lock.py`). A fetch runs without the
   lock, with a note, in three cases: after a wait of 30 s (`WAIT_SECONDS`),
   when the lock file cannot be opened or locked, and in a worker that got no
   state from the caller. The row in
   `.agents/governance/FAIL-OPEN-INVENTORY.md` holds the reason: a holder that
   stopped must not hold every push of the clone. Two fetches without the lock
   can both try to move the same ref, and git then fails one of them. What
   follows is each caller's rule for any failed fetch, the same as in a serial
   run: the CI parity gates and the count ratchets fail, the build-script
   gates and `nl_debt_ceiling` warn and go on with the local ref, and
   `check_adr_lifecycle` ignores the result. So a gate of the second kind can
   read the ref as it was before the other fetch moved it.
6. **Where the pool starts.** The pool starts on POSIX, in the main thread,
   and where `/proc` gives a process its child list and a start time. Elsewhere
   the gates run one at a time and a note says so. Windows is not POSIX and
   macOS has no `/proc`, so both run serial.
7. **Workers start with `spawn`.** Each worker is a new interpreter that
   imports the gate table by name. No worker inherits the caller's threads or
   locks. A worker inherits the standard streams and the environment, then
   sets `SKIP_AUTOFIX=1` and `PYTEST_DEBUG_TEMPROOT` for itself. It adopts
   copies of the caller's base-ref answers and of the notes already printed.
8. **The validator count has a cap.** Workers cut the wall clock and leave the
   work of each gate as it was, so each new gate takes back part of the gain.
   That is why the cap is in this record.
   `tests/validation/test_validator_count_cap.py` holds the count of pre-PR
   gates and of lefthook jobs at the measured count, so a new validator needs
   room made for it or a raised cap with a reason.

To go back to the serial run, remove `--jobs 8` from the `pre-pr-validation`
job in `lefthook.yml`. The default of `--jobs` is 1, and nothing else changes.

## Prior Art Investigation

### What Currently Exists

- **Structure being changed**: the serial loop of
  `scripts/validation/pre_pr.py`, the validator that ADR-049 (Pre-PR
  Validation Gates) created.
- **Lefthook scheduling**: ADR-086 moved hook scheduling to Lefthook. Its
  Context lists "parallel execution" among the work that repository code
  owned before, for hook jobs.
- **Tiers and budgets**: ADR-104 decides which check runs in which tier.

### Historical Rationale

No record states why the runner was serial. The two answers below are an
inference from the code.

- **Why serial?** One process and one loop need no coordination. A gate could
  write a file that the next gate read, and autofix does.
- **What constraints drove the design?** The report is read in sequence order,
  and `--compact` prints only what failed.

### Why Change Now

- **Has the original problem changed?** Yes. The gate table holds 138 rows
  at `e9cd3daffa` (2026-12-20 UTC), and the serial job alone took longer than
  the W8 target in both comparisons above.
- **Is there a better solution now?** The hook already sets `SKIP_AUTOFIX=1`,
  so in the hook no gate changes a tracked file, apart from the one gate that
  `REWRITES_THE_TREE` names and that the hook defers to CI. The writes that
  gates still share, the base-ref fetch among them, have the lock or the
  atomic write of their tool (the shared-writes record).
- **What are the risks of change?** Two gates that share state and that no
  guard names. A stalled worker. A child process that outlives its worker.
  Decision items 2, 3 and 4 answer each.

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Keep the serial runner | No new code and no new way to fail | The job alone took 139.8 s and 223.5 s in the two one-process runs above | The job alone is above the W8 goal of 120 s for the whole hook |
| Make the slowest gates faster | Less work on every push, in every mode | Each gate needs its own change, and the job time stays a sum | Not measured. It adds to this decision and stays open |
| Retire validators | Less work on every push, not only less wall clock | The check is gone everywhere. Each retired validator needs proof that no consumer and no merge gate depends on it | Changes what the repository enforces. W8 kept every gate |
| Cache a verdict for unchanged inputs | A gate with unchanged inputs does no work | Each cached gate needs its whole input set named, and a test that a changed input drops the verdict. A missed input gives a false pass | The false pass is silent. Not measured |
| Move validators to CI only | Shortest hook | The developer learns of the failure after the push. Each moved gate needs a blocking CI job | ADR-104 owns tier placement. Two gates that CI also runs are named as candidates in `gate-latency-w8-proofs.md`, not moved |
| Threads in one process | No process startup, no pickling, no child cleanup | Output capture is per process: `HeldOutput` redirects `sys.stdout`, and a worker redirects file descriptors 1 and 2 with `os.dup2` so that it holds what gate children write. Threads share both. Gates also share module state such as the base-ref caches in `checks_common` | Two gates in two threads would mix their output and their state. Not measured |
| Split the job into several Lefthook jobs | Lefthook already runs jobs in parallel (ADR-086) | One report and one summary JSON become several. Each job pays `uv run`, the imports, and the base-ref check again. Each job is one more named job against the cap of 77 jobs | Moves the sequence order and the single verdict out of the runner. Not measured |
| `ProcessPoolExecutor` with no deadline and no child cleanup | Less code: no deadline, no signal handling, no child records | A stalled worker runs until Lefthook kills the job, and the killed run reports nothing. A gate child outlives a killed worker and overlaps the run in the caller | The failure modes are the ones a hook most needs to report |
| More than 8 workers | 12 workers took 24.1 s and 16 took 22.5 s against 27.7 s for 8, in round 1 of 2 at `5c18e32cf5` on 2026-12-15 | Twice the processes for about 5 s, on a host that other work shares | On that host of 48 CPUs the gain past 8 workers is small (`gate-latency-w8-proofs.md`). No smaller host was measured |

"Not measured" means no run of that design exists. The reason given comes from
the code, not from a timing.

### Trade-offs

- The pool buys wall clock with code. The change adds 9 modules under
  `scripts/validation/` at `d7b3cef956` (2026-12-20): `base_fetch_lock`,
  `pre_pr_jobs`, `pre_pr_pool`, `pre_pr_pool_children`,
  `pre_pr_pool_deadline`, `pre_pr_pool_debug`, `pre_pr_pool_stop`,
  `pre_pr_pool_worker`, and `pre_pr_pooled_gate`. Each has failure paths that
  the serial loop did not need.
- A push can now fail on a pool timeout with every gate green. The serial run
  could instead be killed by Lefthook with no report. The decision takes the
  reported failure, per driver 2.
- The summary JSON records what the pool did (`worker_pool`), so a timing
  record can tell a run of the workers from a run that fell back.
- The pool adds no privilege. The caller signals only the processes that a
  worker of the same run recorded, by pid and start time. The pool directory
  comes from `tempfile.TemporaryDirectory`, which only its user can read. The
  fetch lock file opens with `O_NOFOLLOW` and mode `0600`.

## Amendment 2026-12-21, void timing sets and runs with the CPUs limited

The full text of this amendment moved on 2026-12-24, unchanged, to
`.project-toolkit/analysis/ADR-134-amendments-2026-12-21-and-2026-12-23.md`,
so that this record stays under its 500-line cap. In short: sets 1 to 7 of the
paired method are void, each through a later commit under
`scripts/validation/`, and the amendment lists those commits. At `28c13069fa`
(2026-12-23 UTC) it counts 14 `fix` commits under that path after set 7, and
it says that this record does not show that the code is settled. Two runs with
the CPUs limited to 4 and to 2 took 64.6 s and 108.8 s. Each is one run that
started above the start limit of the method. It changes no Decision item.

## Amendment 2026-12-23, timing set 8

Set 8 is void since 2026-12-23. The full text of the amendment of set 9
says why. The full text of this amendment moved on 2026-12-24 to
`.project-toolkit/analysis/ADR-134-amendments-2026-12-21-and-2026-12-23.md`, with the two sentences of 2026-12-24 that mark set 8 as void. In short: set 8 measured arm B
`676452d9b4` (2026-12-23) at a warm Python p95 of 63.3 s against 179.5 s in
arm A. A third comparison at that commit gave the same 138 gate rows in one
process and with 8 workers. The amendment says that a later change under the
paths of the method's list, outside a merge of `origin/main`, makes set 8
void. It changes no Decision item.

## Amendment 2026-12-24, timing set 9

Set 9 is void since 2026-12-24. The amendment below says why. The full text of
this amendment moved on 2026-12-26, unchanged, to
`.project-toolkit/analysis/ADR-134-amendment-2026-12-24-set-9.md`. In short:
four commits of 2026-12-23 fixed defects in the pool code that reviews found
after set 8, so set 8 is void. Set 9 measured arm B `377dad4f3f` (2026-12-23)
at a warm Python p95 of 67.5 s against 185.8 s in arm A, with a fourth
comparison at that commit. It changes no Decision item.

## Amendment 2026-12-26, timing sets 10 and 11

Later commits under the paths of the method's list made set 9 void, and then
set 10. Set 11 stands. Decision items 1 and 4 each gain one stated exception,
and the decision to use the pool stays. One of the six re-evaluation
triggers was met, by a probe and not by a whole run: see trigger 1 below.

**What made sets 9 and 10 void.** Reviews of this branch on 2026-12-24 found
each defect. The table leaves out the commits that change only comments and
docstrings, and `87560923bb` (2026-12-24), which reads the owner through
another call and changes no behavior.

| Commit | What it changed |
|---|---|
| `6dad185a0c` (2026-12-24) | A worker that still wrote during a stop left a part of the renamed pool directory. `pool_directory` now removes that tree again when the pool ends, and so does a worker that ends through its hard exit. |
| `269793b12d` (2026-12-24) | Another user can make the renamed name first in the shared temp root. The two late removals now run only when the tree has the owner of the pool directory. |
| `3ad671e060`, `0f0c5758a6`, `c2726cf9d0` (2026-12-24) | `BaseRefreshTimeoutError` did not cross the process boundary, a warm-up that timed out dropped the whole worker state, and the workers did not get the timeouts that the caller already met. All three now hold. |

Sets 9 and 10 are the ninth and tenth void sets, and the sentence of
2026-12-21 holds: this record does not show that the code is settled.

**Trigger 1.** Before `3ad671e060` a gate in a worker could pass where the
serial run gives BLOCKED: after a refresh timeout in the caller, the worker
asked the remote again. A probe showed it at `a1d86a5b47` (2026-12-24), and
the same probe gives BLOCKED at `eaebb3abf6` (2026-12-24). One difference
stays. A timeout first met after the pool started is remembered only in the
process that met it, so another process can ask again and pass. The decision
stays: the case needs a remote that times out twice and then answers, and CI
runs the merge gates again.

**Limits at `eaebb3abf6`** (2026-12-24):

- The owner check reads the owner and then removes the tree. A user who can
  replace the tree in between defeats it. It relies on the sticky temp root.
- When the rename is refused, or after a killed caller, a worker that still
  writes can leave a part of the directory.
- `GatePool.close` removes the directory when a drain runs out of time. A late
  read of a gate's spilled output (`pre_pr_pooled_gate.py`) can then raise and
  give a false FAIL row. It cannot turn a failed gate into a pass. It is not
  fixed, and Decision item 4 names the case.

**Set 11.** The paired method ran on 2026-12-24 and 2026-12-25 UTC. Arm B is
`eaebb3abf6` and arm A, the serial arm, is `1ccf63a751` (both 2026-12-24). The
warm Python p95 of arm B is 80.4 s over the 20 kept pairs and 81.2 s with the 4
discarded pairs put back, against the 120 s goal. Arm A has 216.1 s over its 24
scored runs. It has no p95 over the kept pairs, because one arm A run failed in
a shallow clone. Three discarded arm B runs passed 120 s on a loaded host:
146.0 s in the Python sample, and 122.4 s and 137.4 s in the workflows sample.
In set 10 arm B had 76.9 s over the kept pairs and 92.6 s over every scored
run. No run gives the time of a push with all applicable jobs, and all runs
describe one host with 48 CPUs.

One arm B run of 2026-12-25 exited 1: the job `workflow-local-run` failed
once, outside the pool. Its cause was not found, more than 1,700 repeats
passed, and it is not shown to come from outside the branch. All 48 arm B runs
had 8 workers and an empty `gates_run_in_caller`. The results file
(`.project-toolkit/metrics/gate-latency-w8-results.md`) gives each stop,
discarded pair and long wait, and the command that checks a later head.

**Two comparisons.** One run per mode at `c2cf32ab34` (2026-12-24) took 178.2 s
in one process and 35.5 s with 8 workers. One at `86f9f5acf1` (2026-12-26) took
176.5 s and 35.5 s. In each, both runs gave the same 138 gate rows in the same
order with the same state, reason and finding count
(`.project-toolkit/metrics/gate-latency-w8-proofs.md`).

## Amendment 2027-01-01, the limit grows with the host load

PR #8707 (`7e9a567a1f`, 2027-01-01) made the flat 210 s of Decision item 4 a
base that grows with the host load. Item 4 now also gives the current Lefthook
timeout and slot wait, 1200 s and 720 s, in place of 540 s and 60 s.

| Topic | Evidence, cost or limit |
|---|---|
| Reason | In the work on PR #8703, four pushes failed before one passed. One saved log shows that 1 of 139 checks timed out, at a load of about 20 on 8 CPUs (2027-01-01). The PR author did not replay them. That gates slow down with load per CPU is an inference |
| Test | With the base patched to 90 s, 4 of 130 gates timed out without the growth and none with it (2027-01-01). That code was from before a refactor in the same PR. One run on the real 210 s base grew to 420 s and ended at 211.99 s with no timeout; one gate failed, on a type error (2027-01-01) |
| Load | It is read when the base runs out, not at the start, so a run that finishes in time does not change. The load of the run itself counts, so its own workers can raise the limit. Load that fell well before that moment barely counts |
| Other designs | The PR turns down a read at the start, and a cap above 2, for which the Lefthook timeout has no room. It also adds no override setting and no growth during worker startup |
| Costs | A hung gate on a busy host can take 420 s, past the 300 s target of ADR-104. A longer run holds its slot longer, so a queued push can run out of slot wait. After a full 720 s slot wait and growth to 420 s, a late rerun of a gate shares 60 s with launch and the report, and Lefthook can kill it |
| Open gap | No re-evaluation trigger names a push that fails at the grown limit after a start load of 16.0 or more |

## Consequences

### Positive

- The pre-push job runs the same gates in less time on a host with free CPUs:
  27.2 s and 33.0 s against 139.8 s and 223.5 s in the two Context comparisons.
  The full text of the amendment of 2026-12-21 says which commits they describe.
- A lost worker and a refused start each have a tested outcome and a note on
  standard error. A stalled gate fails with a timeout row, and the standard
  error of its worker is replayed when there is any.
- The count cap makes the next validator a visible decision.

### Negative

- More code to keep correct: process lifetime, signals, and `/proc` reads.
  The full text of the amendment of 2026-12-21 lists the commits that followed
  each timing set and the count of later fixes. The later amendments add
  fixes that followed sets 8, 9 and 10; they are not among that count.
- A pooled run fails when a gate has no result at the limit of item 4 (210 s,
  at most 420 s), where a serial run goes on for as long as Lefthook allows.
- A gate that runs in the caller after a lost worker has no limit of its own.
  It can run until Lefthook kills the job, and that run reports nothing.
- macOS and Windows contributors keep the serial time.
- No run exists on a host with fewer than 8 CPUs. There the runner starts
  fewer workers, and the gain is unknown. The amendment of 2026-12-21 gives
  two runs with the CPUs limited on the large host, each one sample.
- The invariant in Decision item 2 rests on a test with a stated gap and on a
  written record, not on an operating system boundary. A gate that writes
  through a script the test cannot see would race with no failing test.
- The caller stops a recorded child by pid after it checks the start time.
  The check narrows the race with a reused pid and does not close it
  (`pre_pr_pool_children`): a signal can reach a later process of the same
  user.
- The directory of the fetch lock file has no owner check and no mode check.
- A fetch without the lock can leave a gate that only warns on a failed fetch
  with the ref as it was (Decision item 5).
- A gate's time in a pooled run is its own time under CPU contention, so
  per-gate times of the two modes do not compare directly. Since `fdae262211`
  a scan that goes through `ordered_process_pool` runs in one process inside
  a worker: one gate went from a median of 2.88 s to 13.55 s (amendment of
  set 9, arm B before and after).
- One stop path has no deadline: when the shutdown thread cannot start,
  `GatePool.close` stops the workers with the pool directory in place, and
  that call can wait for the lock of a broken executor (amendment of
  set 9).
- A stop of the pool can still leave a part of its directory, and one read
  after a spent drain can give a false FAIL row (amendment of 2026-12-26).
- A refresh timeout first met inside the pool stays local to one process, so a
  pooled run can pass a gate that a serial run blocks (same amendment).

### Neutral

- Direct runs of `pre_pr.py` without `--jobs`, and CI, stay serial.
- Lefthook still owns the job, its group, and its outer timeout.

## Impact on Dependent Components

| Component | Change |
|---|---|
| `lefthook.yml` | The `pre-pr-validation` job passes `--jobs 8` |
| The summary JSON of `pre_pr.py` | Gains the `worker_pool` object. The W8 timing records read it |
| `.project-toolkit/devops/SHIFT-LEFT.md` | Describes the runner under `--jobs` and its notes |
| `.agents/governance/FAIL-OPEN-INVENTORY.md` | Gains the row for `base_fetch_lock.py` |
| `tests/validation/test_validator_count_cap.py` | New. A new gate or lefthook job fails it until the cap moves |

## Re-evaluation Triggers

Revisit this record when one of these happens. Owner: repository maintainer.

- A pooled run and a serial run of the same tree differ in a gate verdict.
- A second gate joins `REWRITES_THE_TREE`, or the writers test gains an entry
  that keeps a run serial in the hook.
- A push fails on the pool deadline when the 1-minute load at its start was
  under 16.0, the start limit of the paired method.
- The warm pre-push p95 of the paired method passes 120 s again.
- A host with fewer than 8 CPUs shows a pooled run that is slower than its
  serial run.
- A contributor on macOS or Windows needs the pooled time.

## Related Decisions

- [ADR-049](ADR-049-pre-pr-validation-gates.md): the runner and its gates.
- [ADR-086](ADR-086-lefthook-local-hook-orchestration.md): Lefthook owns job
  scheduling and outer timeouts. This record schedules gates inside one job
  and gives the pool an inner timeout with the intent of item 9.
- [ADR-104](ADR-104-gate-tier-placement-and-budgets.md): tier placement and
  the pre-push target. This record moves no gate between tiers and changes no
  target.

## References

- `.project-toolkit/metrics/gate-latency-w8.md`: the paired method.
- `.project-toolkit/metrics/gate-latency-w8-proofs.md`: the comparison of one
  process against workers, the worker count trials, and the count cap.
- `.project-toolkit/metrics/gate-latency-w8-shared-writes.md`: the shared
  writers and their guards.
- `.project-toolkit/devops/SHIFT-LEFT.md`: how the runner behaves under
  `--jobs`.
