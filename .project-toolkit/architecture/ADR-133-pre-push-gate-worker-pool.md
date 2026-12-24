---
id: ADR-133
status: accepted
date: 2026-12-24
decision-makers: []
supersedes: []
superseded-by: null
explainer: null
implemented: true
review-by: 2027-01-31
---
<!-- # taste-lint: ignore file-size, one accepted decision record with its dated amendment; the debate logs and the claims ledger cite its items by number, so splitting breaks those references. -->

# ADR-133: The Pre-Push Gate Runner Starts Its Gates in Worker Processes

## Status

Accepted. The `adr-review` panel of six seats reached consensus on this text
in round 2 on 2026-12-20, and the review set this status. No person is named
as decision maker, and the owner can reopen the record with a new review. The
debate log, `.project-toolkit/critique/ADR-133-debate-log.md`, holds each vote
and each dissent.

The record was accepted on 2026-12-20 and amended on 2026-12-21. The amendment
adds the history of the void timing sets and two runs with the CPUs limited,
and changes no Decision item. Its review is in
`.project-toolkit/critique/ADR-133-debate-log-2.md`. Two passages of the
amendment and the first Negative line were corrected on 2026-12-23 after a
review of the change; the review of that correction is in
`.project-toolkit/critique/ADR-133-debate-log-3.md`.

A second amendment of 2026-12-23 adds timing set 8 and a third comparison of
one process against workers. It changes no Decision item. Its review is in
`.project-toolkit/critique/ADR-133-debate-log-4.md`. The review of the edits
that followed its votes is in
`.project-toolkit/critique/ADR-133-debate-log-5.md`.

A third amendment of 2026-12-24 records that set 8 is void and adds timing
set 9 and a fourth comparison of one process against workers. It changes no
Decision item. Its review is in
`.project-toolkit/critique/ADR-133-debate-log-6.md`.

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
   of the serial run, unless the pool deadline passes (item 4).
   `tests/validation/test_pre_pr_jobs_equivalence.py` compares the two runs on
   those and on both output streams. Five differences are known:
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
   a worker result, and shutdown. The clock starts when the pool opens, after
   the wait for a heavy-stage slot.
   - Where 210 s comes from: the job declares a run budget of 240 s
     (`PRE_PR_OUTER_CAP_SECONDS` in `lefthook.yml`; ADR-104 says the job
     "carries its own 240s cap"). The deadline is that budget less 30 s for
     cleanup and the report.
   - Lefthook's own timeout for the job is 9 minutes (540 s), and the slot
     wait takes at most 60 s of it. So on a host a run with workers can fail
     at 210 s where Lefthook allows more time. One of the two one-process
     runs above took 223.5 s. A run with workers that needs that long fails.
   - ADR-086 Decision item 9 gives each Python subprocess invocation "an
     inner timeout shorter than Lefthook's outer job timeout". The pool is not
     one such invocation; the deadline applies the same intent to the pool as
     a whole. `tests/validation/test_pre_pr_pool_lost.py` checks it against
     both budgets.
   - A gate that is still without a result at the deadline fails validation
     and never starts again in the caller. Each start of a gate also has an
     alarm of at most 30 s (`START_SECONDS`). A shutdown that passes the
     deadline fails the run only when a gate is still unfinished; otherwise
     the workers are stopped and a note gives the wait.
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

A review of the change that adds the pool asked for two facts that the text
above leaves out. Neither changes a Decision item.

**The void timing sets.** The Context cites the two comparisons in which the
pool gave the serial verdict. It does not say how often the pool code changed
after a measurement. Sets 1 to 7 of the paired method are void, and on
2026-12-21 no other set exists. Each time, a commit changed
`scripts/validation/` after the measured commit, which is the rule of the
method for void numbers:

| Set | What the later commit changed | Commit |
|---|---|---|
| 1 | A pool that could not start a worker ended `pre_pr.py` with a traceback | `74b16b56e9` (2026-12-15) |
| 2 | A type suppression in the fetch lock and a worker test with no assertion raised two ratchet counts | `7c4e633dfa` (2026-12-16) |
| 3 | Unbounded waits and output retention in the runner, with the refactor `0f61ca1104` (2026-12-17) | `1708f33c3e` (2026-12-17) |
| 4 | Stale policy settings, lost results after a timeout, and incomplete child discovery | `44e9394c7f` (2026-12-17) |
| 5 | Worker startup, environment inheritance, cleanup, timeout reporting, and compact output | `4a568af221` (2026-12-17) |
| 6 | Worker termination, the handling of a first submission that fails, and stderr capture | `272784b0b2` (2026-12-17) |
| 7 | Gate results after a lost worker or a spent pool deadline | `35c6cb33ce` (2026-12-18) |

The sources are `.project-toolkit/metrics/gate-latency-w8-set-2.md` for sets 1
to 6 and `.project-toolkit/metrics/gate-latency-w8-results.md` for set 7. The
dates are those of the source files; `7c4e633dfa` is 2026-12-17 in UTC.

The changes after sets 1 and 3 to 7 fixed defects in the pool or in the runner
that reads it, and the change after set 2 followed two count checks that
failed. All 7 sets ran while the pool was still changing, and a later change
under `scripts/validation/` made each one void. That shows the cost of change
while the code was built. It gives no rate for later code, and this record
does not show that the code is settled. At `28c13069fa` (2026-12-23 UTC), 14
commits of type `fix` on the first-parent line of the branch changed
`scripts/validation/` after `35c6cb33ce` (2026-12-18). The tracked tree holds
no timing set after set 7, so none of them made a set void. Three of them,
`744d98be12` (2026-12-20 UTC), `84762e298d` (2026-12-21 UTC) and `28c13069fa`
(2026-12-23 UTC), each changed a pool module and name a review round of the
change in the commit message.

The two rows of the Context table describe `bd57d1fac5` and `aed1e67cad`, not
the head of the branch. `bd57d1fac5` is the commit that set 7 measured, so for
the paired method that row is as void as set 7: its times are true for that
commit and are no result of the code that ships. Later commits of the branch
changed `scripts/validation/` after `aed1e67cad` too, and this record holds no
comparison of one process against workers at a later commit.

**Runs with the CPUs limited.** "No run exists on a host with fewer than 8
CPUs" is a statement about a host, and no such host ran the job. Two runs of
the job at `84762e298d` (2026-12-21 UTC) on the 48-CPU host, with the CPUs
limited to 4 and to 2 by affinity, took 64.6 s and 108.8 s and exit 0
(`.project-toolkit/metrics/gate-latency-w8-proofs.md`). Each is one run, and
each started above 16.0, the start limit of the paired method: at 1-minute
loads of 33.12 and 24.08. The 3 FAIL rows of each run are advisory.
The run with 2 CPUs started when the run with 4 CPUs ended. Each run is one
sample of the cost of fewer workers against the 210 s deadline of Decision
item 4. One sample sets no upper limit on that cost. The two runs do not show
the memory, the disk, or the CPU speed of a small host. With one CPU no pool
opens, so no pool deadline applies.

## Amendment 2026-12-23, timing set 8

Set 8 is void since 2026-12-23. The amendment of 2026-12-24 below says why
and gives set 9. The text of this section stays as written on 2026-12-23.

The amendment of 2026-12-21 says that the tracked tree holds no timing set
after set 7, and that this record holds no comparison of one process against
workers at a commit later than `aed1e67cad`. Both were true when written. Set
8 and one more comparison now exist. Neither changes a Decision item. On
2026-12-23 set 8 and that comparison meet none of the six re-evaluation
triggers.

**Set 8.** The paired method ran again on 2026-12-23 UTC. Arm B is
`676452d9b4` (2026-12-23), the branch with the pool. Arm A, the serial arm,
is `16a0f69152` (2026-12-23), the `origin/main` commit that arm B contains.
Over 20 warm Python pairs on 2026-12-23 the p95 of the hook was 179.5 s in
arm A and 63.3 s in arm B, against the 120 s goal of the workstream. The
method gives a p95 for that sample alone. The longest arm B run of any sample
of the set took 90.3 s on 2026-12-23, in the warm workflows sample. All 36
arm B runs of the set on 2026-12-23, 33 scored and 3 not scored, exited 0
with 8 workers and an empty `gates_run_in_caller`: no gate that the pool was
offered ran in the caller (`PoolUse.summary` in
`scripts/validation/pre_pr_jobs.py` builds that list from the offered gates).
The pool was offered 132 of the 138 gate rows in each of those runs
(`.project-toolkit/metrics/gate-latency-w8/worker-pool-set8.json`). That
record holds two counts and an empty list for each run, and so no gate name.
The runner offers the pool no row that it skips before the pool opens
(`started_gates` in the same module). The comparison below, at the same
commit on 2026-12-23, holds 6 such rows of its 138: 4 with the reason
`policy.already_run` and 2 with `policy.ci_owned`
(`.project-toolkit/metrics/gate-latency-w8/pre-pr-one-process-against-workers.json`,
which names them). That 6 is also 138 less 132. The times are in
`.project-toolkit/metrics/gate-latency-w8-results.md`. They describe one host
with 48 CPUs on one day.

The 14 `fix` commits that the amendment of 2026-12-21 counts at `28c13069fa`
(2026-12-23 UTC) are ancestors of `676452d9b4` (2026-12-23), so set 8 measured
them. The commit that adds this amendment follows `676452d9b4` and changes no
path of the method's list: `lefthook.yml`, `pyproject.toml`, `uv.lock`,
`scripts/validation` and `scripts/metrics`. The results file holds the
command that checks the branch at any later head. A later change under those
paths, outside a merge of `origin/main`, makes set 8 void, as a change under
`scripts/validation/` did for sets 1 to 7. One standing set does not show
that the code is settled.

**A third comparison.** One run per mode at `676452d9b4` on 2026-12-23 UTC
took 165.9 s in one process and 30.8 s with 8 workers, at 1-minute loads of
7.33 and 2.20. Both runs gave the same 138 gate rows in the same order on
2026-12-23, with the same state, reason and finding count in each row
(`.project-toolkit/metrics/gate-latency-w8-proofs.md`). Like the two rows of
the Context table, it is one run per mode and not a controlled comparison.
The load was higher at the start of the one-process run. The count of two
comparisons in the Context, in the first Positive line and in the Rationale
row for the serial runner is that of 2026-12-20. With this one there are
three on 2026-12-23, and it is the only one at the commit that set 8
measured. The record of the first Context row moved to
`.project-toolkit/metrics/gate-latency-w8/pre-pr-one-process-against-workers-bd57d1fac5.json`,
and the proofs file keeps its figures in one paragraph.

**The share of the job.** The Context reads "80% or more" from the stage
record of set 7 (2026-12-18). The stage record now holds set 8 (2026-12-23).
There the job is 80%, 80% and 82% of the summed job p50 values of arm A in
the Python, Markdown and workflows samples, as whole percents. The Markdown
share is 138.7 s of 173.9 s. That is 79.8% to one decimal place, so under
80%. The Context sentence holds for set 7 and for two of the three samples
of set 8. The job is the largest stage of arm A in all three.

## Amendment 2026-12-24, timing set 9

The amendment of 2026-12-23 says that a later change under the paths of the
method's list, outside a merge of `origin/main`, makes set 8 void. Four
commits of 2026-12-23 made that change, so set 8 is void. Set 9 and a fourth
comparison now exist. Neither changes a Decision item. On 2026-12-24 set 9
and that comparison meet none of the six re-evaluation triggers. The fourth
trigger reads the hook with the pool: the warm p95 of arm B is 67.5 s. The
185.8 s of arm A is the serial hook that the pool replaces. The fifth and
sixth triggers stay untested: the host has 48 CPUs and runs Linux.

**What made set 8 void.** Reviews of pull request 8376 (2026-12-23) found
three defects in the pool code, and a review of the third fix found that the
fix could fail. Four commits fixed them.

| Commit | What it changed |
|---|---|
| `fdae262211` (2026-12-23) | A gate in a worker could start a second pool of scan processes (`ordered_process_pool`). A worker records and stops only its own children, so a killed worker left those processes running. A process that a pool started now scans in one process. |
| `a4a4ab99f2` (2026-12-23) | A gate child whose start time could not be read on one pass was never recorded, so the caller had no pid to stop (`pre_pr_pool_children`). |
| `532e251dc9` (2026-12-23) | A close after an abort or a spent deadline asked the executor to stop its workers first. When a worker had died and a gate blocked `SIGTERM`, that call could wait without end. The close now removes the pool directory first, and each worker's watch thread then ends its process. |
| `87082c2063` (2026-12-23) | The removal of the tree could leave the directory in place when a worker wrote into it. The close now renames the directory first, so its name is gone in one step (`pre_pr_pool_stop.remove_directory`). When the rename is refused, the tree is removed in place as before, and the earlier gap stays for that case. |

Set 8 is the eighth void set. These fixes came after the review accepted the
record, and the sentence of 2026-12-21 holds: this record does not show that
the code is settled. The fixes change no stop path other than those of the
table. One of the others, the branch of `GatePool.close` for a shutdown
thread that did not start, still stops the workers with the directory in
place. That stop call has no deadline of its own. The comment in
`GatePool.close` says that the call waits for a lock, and that the manager
thread of a broken executor can hold that lock until every worker ends. In
this branch nothing asked the executor to shut down, so the wait needs a
broken executor.

**Set 9.** The paired method ran again on 2026-12-23 and 2026-12-24 UTC. Arm
B is `377dad4f3f` (2026-12-23), the branch with the pool and the four fixes.
Arm A, the serial arm, is `f4bba9ee56` (2026-12-23), the `origin/main` commit
that arm B contains. Over 20 warm Python pairs the p95 of the hook was 185.8 s
in arm A and 67.5 s in arm B, against the 120 s goal of the workstream. The
method gives a p95 for that sample alone. Both arms leave out
`push-ref-policy`, and the Python fixture starts 21 of the 25 named jobs of
the hook, so set 9 does not give the time of a push with all applicable jobs.
The longest arm B run of any sample of the set took 113.2 s on 2026-12-24, in
the warm workflows sample. All 36
arm B runs of the set, 33 scored and 3 not scored, exited 0 with 8 workers,
132 of the 138 gates offered to the pool and an empty `gates_run_in_caller`
(`.project-toolkit/metrics/gate-latency-w8/worker-pool-set9.json`). The local
`origin/main` moved five times during the set through fetches from outside
the session, and the results file gives each move. The five commits change
one file under the paths of the method's list,
`scripts/metrics/sg_reference_ab.py`. Neither arm holds that change, and in
each arm and class the 138 gates gave the same state and reason in every run.
The times are in
`.project-toolkit/metrics/gate-latency-w8-results.md`. They describe one host
with 48 CPUs, shared with other work, on two days. The highest 1-minute load
at the end of a run was 19.89 in set 9 (2026-12-24). Each pair ran arm A
first, and arm B started at the lower median load in every sample: 3.88
against 8.32 in the warm Python sample. The method does not separate the
effect of that order.

The commit that adds this amendment follows `377dad4f3f` and changes no path
of the method's list. The results file holds the command that checks the
branch at any later head. A later change under those paths, outside a merge
of `origin/main`, makes set 9 void as it did set 8.

**The cost of the first fix.** `fdae262211` trades time for a clean stop. The
gate `Legacy .agents Write Targets` no longer starts scan processes of its own
inside a worker. Its median over the 20 warm Python pairs of arm B was 2.88 s
in set 8 (2026-12-23) and is 13.55 s in set 9 (2026-12-24). The job p50 of
arm B in that sample was 31.5 s in set 8 and is 34.2 s in set 9. The two sets
ran at different loads, so that difference is not the cost of the fix alone.

**A fourth comparison.** One run per mode at `377dad4f3f` on 2026-12-24 UTC
took 190.5 s in one process and 34.0 s with 8 workers, at 1-minute loads of
12.88 and 5.40. Both runs gave the same 138 gate rows in the same order, with
the same state, reason and finding count in each row
(`.project-toolkit/metrics/gate-latency-w8-proofs.md`). It is one run per
mode and not a controlled comparison, and the load was higher at the start of
the one-process run. With this one the tracked tree holds four comparisons,
counted on 2026-12-24, and it is the only one at the commit that set 9
measured. The record of the
third moved to
`.project-toolkit/metrics/gate-latency-w8/pre-pr-one-process-against-workers-676452d9b4.json`.

**The share of the job.** The stage record now holds set 9 (2026-12-24).
There the job is 80%, 80% and 82% of the summed job p50 values of arm A in
the Python, Markdown and workflows samples, as whole percents. The Markdown
share is 141.0 s of 176.7 s. That is 79.8% to one decimal place, so under
80%. The amendment of 2026-12-23 gives the same 79.8% for set 8. The job is
the largest stage of arm A in all three.

## Consequences

### Positive

- The pre-push job runs the same gates in less time on a host with free CPUs:
  27.2 s and 33.0 s against 139.8 s and 223.5 s in the two comparisons above.
  The amendment of 2026-12-21 says which commits those describe.
- A lost worker and a refused start each have a tested outcome and a note on
  standard error. A stalled gate fails with a timeout row, and the standard
  error of its worker is replayed when there is any.
- The count cap makes the next validator a visible decision.

### Negative

- More code to keep correct: process lifetime, signals, and `/proc` reads.
  The amendment of 2026-12-21 lists the commits that followed each timing set
  and the count of later fixes. The amendment of 2026-12-24 adds four fixes
  that followed set 8; they are not among that count.
- A pooled run fails when its workers pass 210 s, where a serial run would
  go on for as long as Lefthook allows.
- A gate that runs in the caller after a lost worker has no limit of its own.
  It can run until Lefthook kills the job, and that run reports nothing.
- macOS and Windows contributors keep the serial time.
- No run exists on a host with fewer than 8 CPUs. There the runner starts
  fewer workers, and the gain is unknown. The amendment of 2026-12-21 gives
  two runs with the CPUs limited on the large host.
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
  a gate that scans with its own pool scans in one process inside a worker:
  one gate went from a median of 2.88 s to 13.55 s (amendment of 2026-12-24).
- One stop path has no deadline: when the shutdown thread cannot start,
  `GatePool.close` stops the workers with the pool directory in place, and
  that call can wait for the lock of a broken executor (amendment of
  2026-12-24).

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
