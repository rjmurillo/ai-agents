---
type: metrics
id: gate-latency-w8-set-2
title: Registrations of the second and later sets of the paired pre-push latency runs for workstream W8
created: 2026-12-15
status: draft
---
<!-- # taste-lint: ignore file-size, the registrations of every set after the first in the order they were made; the results file and the claims ledger of ADR-134 cite this file by name for each set, so splitting breaks those references. -->

# Registrations of the second and later sets of runs for workstream W8

Sets 2 to 10 are void under the rule of the method, and the sections below
record why. Set 11 is the last set this file registers on 2026-12-26.
`gate-latency-w8-results.md` holds the records of the set that stands and
the command that shows whether it still stands. The `status` field of the
six W8 metrics files is `draft` on 2026-12-26. It does not say whether a
set stands; that command does.

The registration of the second set was committed before the first run of that
set. It reads no run time of that set, because none existed. The method is
`gate-latency-w8.md`. That registration did not change its text; the method
file dates each later change.

## Why the runs are made again

The first set measured arm B at `6f3fa5007ef848cbd11b76cdb781926f832e1118`
(2026-12-15). After that set, a review found a defect in
`scripts/validation/pre_pr_pool.py`: a worker pool that could not start a
worker ended `pre_pr.py` with a traceback. Commit `74b16b56e9` (2026-12-15)
fixed it. That commit changes a file under `scripts/validation/`, so the
section "What makes the numbers void" of the method applies: the numbers of
the first set are void, and the runs are made again.

The first set is not the result of this branch. Its arm B p95 over the kept
warm `python` runs was 63.8 s, and 71.9 s over every scored run. The record of
its 74 runs stays in the repository under a name that carries its commit,
`gate-latency-w8/load-record-void-6f3fa5007e.json`, so both figures can be
calculated again. The second set is reported whatever its figures are. No
third set is made to get a better sample.

## What stays

Every rule of the method: the run command, the one job left out, the order
A B A B, the samples and their counts, the percentile method, the start rule
and the discard rule for load, the rule for runs that do not exit 0, the merge
of the runs, and the rule for what makes the numbers void.

## What changes

Two values change. No rule changes.

| Value | First set | Second set |
|---|---|---|
| Arm A, `origin/main` | `b22a41ed3ae7e199156b569865e7cb9c75dcc16e` (2026-12-15) | `2638cc2d8e7388a687b23dd22e7fe29882bb672f` (2026-12-15) |
| Arm B | `6f3fa5007ef848cbd11b76cdb781926f832e1118` | the commit named in Results |

The method puts arm B at this branch "with that `origin/main` merged in".
After the first set, `origin/main` at `2638cc2d8e` was merged into this branch
(merge `0e6cfab54f`, 2026-12-15), so every commit that holds the fix also holds
that `origin/main`. An arm A at `b22a41ed3a` would then differ from arm B by
this change and by 2 more commits of `main` (range `b22a41ed3a..2638cc2d8e`,
2026-12-15). Arm A moves to `2638cc2d8e` to keep the two arms on one `main`.

## Records

The records of the second set take the names that the method gives, in
`gate-latency-w8/`. They replace the files of the first set there, which
described a commit that is not the measured one. The run record of the first
set is kept under the name given above.

The comparison of one process against 8 workers, gate by gate, is taken again
at the last commit that changes a file under `scripts/`.

## Replacement after the lock fix, 2026-12-16

The type suppression in the optional file lock raised the type-ignore count
from 35 to 36. A worker test raised the count of tests without an assertion
from 465 to 466. Both checks failed on 2026-12-16 at `49972b3fd6`.
The fix in `7c4e633dfa` (2026-12-16) changes
`scripts/validation/base_fetch_lock.py`. Under the original method this
voids the second set. Its load record and tables remain in the history at
`49972b3fd6` (2026-12-16). At `49972b3fd6` (2026-12-16) its warm Python table
has 22 scored pairs. The load rule discarded pairs 17 and 19 and kept 20. Over the kept
pairs, p95 was 173.5 s in arm A and 61.6 s in arm B. Over every scored run,
p95 was 218.7 s in arm A and 61.6 s in arm B. Read the record with
`git show 49972b3fd6:.project-toolkit/metrics/gate-latency-w8/load-record.json`.

Use the same method for the replacement runs. Arm A starts at
`90008e0fa2` (2026-12-17 UTC), the main commit included in arm B. Arm B
starts at the commit that records this note. Each fixture branch adds
`-set3` to its existing name to preserve the previous fixtures. Keep
all load exclusions, failed runs and both p95 figures under the same rules.
The change to the lock requires this run regardless of the prior result.

### Fixture bases for set 3, 2026-12-17 UTC

Before any set 3 run, the count checks required further worker changes.
Commit `f9a618a680` cleared the anti-slop increases and `82c8eeda78` brought
the three shared modules back under the file limit on 2026-12-17 UTC.
The original set 3 fixtures were never measured. This entry replaces
their branch names and arm B base.

- Arm A uses `90008e0fa296b1afdbf5ea384b95729826a8395b` (2026-12-17 UTC).
- Arm B uses `82c8eeda785d46045f5afbb6b7fd59281f7f4747` (2026-12-17 UTC).
- Both use the suffix `-set3b` to preserve the unused fixture branches.
  The fixture edits, sample order, load rules, and reporting rules stay
  as specified in `gate-latency-w8.md`.

The reverse citation check found two shifted references before measurement.
Commit `dcbacc2a4b3c8250c7c42674a12b71bc396704c4` (2026-12-17 UTC)
corrected them, including one inside the validation directory. This is
the new arm B base. Both arms now use `-set3c`. No set 3 or set 3b
fixture was timed. Arm A and the method are unchanged.

## Replacement after worker review, 2026-12-17 UTC

The third set measured `dcbacc2a4b` (2026-12-17 UTC). Its results and
load record remain in the history at `db7876cc58` (2026-12-17 UTC).
Review found unbounded waits and output retention. The fixes change
the validation runner and invalidate those timings under the original
method in `gate-latency-w8.md`.

For set 4, arm A uses `cff9edab670f0bf839fe3e50fd77168ccd6e6a39`
(2026-12-17 UTC). Arm B uses the commit that records this entry and
includes that main commit. Both fixture branch names use the suffix
`-set4`. Keep the original fixture edits, alternating order, sample
counts, load thresholds, failure rules, reporting and percentile method.
Both arms omit only `push-ref-policy` from the jobs selected by each
fixture. Record the actual push separately with all applicable jobs enabled.

### Final fixture base before set 4, 2026-12-17 UTC

The count checks found nine rule increases at `1708f33c3e` (2026-12-17).
The code quality check also flagged mutable deadline state. The commit
that adds this paragraph corrects those findings and replaces the arm B
base above. No fixture has been timed for set 4. Arm A and the method
stay the same.

## Record of the void third set, 2026-12-17 UTC

The third set measured arm A at `90008e0fa2` (2026-12-17) and arm B at `dcbacc2a4b` (2026-12-17).
The set is void. It is not the result of this branch.

After `dcbacc2a4b` (2026-12-17) these commits of this branch changed files on the method's list.
The section "What makes the numbers void" of `gate-latency-w8.md` applies.

- `0f61ca1104` (2026-12-17): refactor(validation): encapsulate the deadline and isolate timeout assertions
- `1708f33c3e` (2026-12-17): fix(validation): bound worker waits and output and preserve fetch diagnostics

This command printed those 2 commits at `0f61ca1104` (2026-12-17).

```text
git log --oneline --first-parent --no-merges dcbacc2a4b..0f61ca1104 -- lefthook.yml pyproject.toml uv.lock scripts/validation scripts/metrics
```

The record of the 72 runs of the third set stays as `gate-latency-w8/load-record-void-dcbacc2a4b.json`, from `db7876cc58` (2026-12-17).
It has the same bytes as `gate-latency-w8/load-record.json` at `db7876cc58` (2026-12-17), git blob `5cb7af3a6a`.
The table gives its kept runs. The load rule discarded 0 runs of that set at `db7876cc58` (2026-12-17).
The figures can be calculated again from that file.

| Sample | Arm | Kept runs | p50 (s) | p95 (s) | Min (s) | Max (s) |
|---|---|---|---|---|---|---|
| `python`, warm | A, before | 20 | 165.2 | 167.3 | 163.2 | 169.6 |
| `python`, warm | B, after | 20 | 55.0 | 56.5 | 54.3 | 58.2 |
| `python`, cold | A, before | 3 | 166.0 | not given | 163.6 | 166.7 |
| `python`, cold | B, after | 3 | 55.6 | not given | 54.5 | 55.9 |
| `markdown`, warm | A, before | 5 | 146.3 | not given | 144.7 | 154.3 |
| `markdown`, warm | B, after | 5 | 53.9 | not given | 52.8 | 61.9 |
| `workflows`, warm | A, before | 5 | 190.6 | not given | 190.3 | 195.1 |
| `workflows`, warm | B, after | 5 | 81.4 | not given | 81.2 | 82.3 |

The fourth set is the result of this branch whatever its figures are.
(That sentence is the commitment of its day. The code-change rule of the
method later made the fourth set void: see the replacement sections below.)

## Replacement after the worker policy fix, 2026-12-17 UTC

Set 4 measured arm B at `0f61ca1104` (2026-12-17). The results at
`c2db93b3ef` (2026-12-17) cover 72 runs. The kept and every-run warm
Python p95 values for arm B were both 60.1 s. The original load record
is preserved as `gate-latency-w8/load-record-void-0f61ca1104.json`.

Commit `44e9394c7f` (2026-12-17) changes the worker and pool under
`scripts/validation/`. It corrects stale policy settings, lost results
after a timeout and incomplete child discovery. That change voids set 4
under "What makes the numbers void" in `gate-latency-w8.md`.

For set 5, arm A uses `680237fcaa7d4c09af5cc0d297c401ac0e5f94a4`
(2026-12-17). Arm B uses the commit that adds this entry, which includes
the same main commit. Both fixture branches for each change class use
the suffix `-set5`. Preserve the edits, alternating order, samples,
load rules, failure rules and percentile calculations. Both arms omit
only `push-ref-policy` from the jobs selected by the fixture. Report the
real push time separately. The correction to the original estimate
changes no sampling or acceptance rule.

## Replacement after the worker startup fix, 2026-12-17 UTC

Set 5 measured arm B at `0d207d0736` (2026-12-17). The 72 runs at
`7c20d28a96` (2026-12-17) gave 57.5 s for both kept and every-run
warm Python p95 in arm B. The original load record is preserved as
`gate-latency-w8/load-record-void-0d207d0736.json`.

Commit `4a568af221` (2026-12-17) changes worker startup, environment
inheritance, cleanup, timeout reporting and compact output under
`scripts/validation/`. That voids set 5 under "What makes the numbers
void" in `gate-latency-w8.md`. The earlier report reversed the starting
load comparison for workflows. The median was 6.31 for A and 6.59 for B.
The correction changes no run, load decision or percentile.

Set 6 uses `3d741045c38bede94b2349dc0dbc918e5332553c` (2026-12-17)
for arm A and the commit adding this entry for arm B. Arm B contains
the same main commit. Both fixture branches per change class use the
suffix `-set6`. Keep the fixture edits, alternating order, samples,
load rules, failure rules and percentile calculations. Both arms omit
only `push-ref-policy` from jobs selected by each fixture. Report the
real push time separately in the pull request.

### Final fixture base before set 6, 2026-12-17 UTC

The full pre-PR check at `e211b3294c` (2026-12-17) found increases
in 13 lint rules before any timed run. The commit adding this paragraph
corrects the worker and test code and replaces that commit as arm B.
Arm A stays at `3d741045c3` (2026-12-17). Use the suffix `-set6b`
for both arms to keep the unused branches intact. No sample or decision
rule changes.

The quality scan at `55c9714ea7` (2026-12-17) found a cohesion
regression before fixture creation. Arm B uses the commit adding this
paragraph, which combines the two output cleanup paths. No run used
the earlier revision. Keep the `-set6b` suffix and all rules above.

## Replacement after the worker termination fix, 2026-12-17 UTC

Set 6 measured arm B at `6e7e5133d3` (2026-12-17). The 72 runs at
`82ca4a9e69` (2026-12-17) gave a warm Python p95 of 57.9 s for arm B
over both kept and all scored runs. The original record is preserved
as `gate-latency-w8/load-record-void-6e7e5133d3.json`.

Commit `272784b0b2` (2026-12-17) changed worker termination, first
submission failure handling and stderr capture in `scripts/validation/`.
This voids set 6 under "What makes the numbers void" in
`gate-latency-w8.md`.

Set 7 uses `b3b27f5940ba38ebfc0736595a14d129136830c1` (2026-12-17)
for arm A. Arm B is the commit adding this entry, which includes that
same base. Use the suffix `-set7` on both fixture branches per class.
Keep the fixture edits, alternating order, sample sizes, load rules,
failure rules and percentile calculations. Both arms omit only
`push-ref-policy` from the jobs selected by the fixture. Report the real
push time separately in the pull request.

## Replacement after the worker review fixes, 2026-12-23 UTC

Set 7 measured arm B at `bd57d1fac5` (2026-12-17). Its tables stay in
`gate-latency-w8-results.md` until the records of set 8 replace them.
Commit `35c6cb33ce` (2026-12-18) and later review fixes change the worker
pool and the gate runner under `scripts/validation/`. That voids set 7
under "What makes the numbers void" in `gate-latency-w8.md`.

This entry was committed before any run of set 8. It reads no run time
of that set, because none existed.

- Arm A uses `16a0f6915287f3e3d9458ac04b2f08e4dec73347` (2026-12-23),
  the `origin/main` commit that arm B contains.
- Arm B uses the commit that adds this entry.
- Both fixture branches per change class use the suffix `-set8`.

Keep the fixture edits, alternating order, sample sizes, load rules,
failure rules and percentile calculations. Both arms omit only
`push-ref-policy` from the jobs selected by the fixture. Report the real
push time separately in the pull request.

Two rules of the method apply to a set for the first time.

- The section "Arm B runs that fall back from the workers", with its
  note of 2026-12-20: an arm B run that exits 0 must hold `workers`
  equal to 8, `gates_offered` above 0 and an empty `gates_run_in_caller`.
  The session copies each `worker_pool` object into
  `gate-latency-w8/worker-pool-set8.json`.
- The note of 2026-12-20 in "Method": both arms run with the headroom
  wait of at most 60 s. Arm A holds main commit `e7ca05ddba` (2026-12-20).

The session runs the samples in this order: warm `python`, warm
`markdown`, warm `workflows`, cold `python`. The cold sample is last
because it moves the caches of each arm out of the worktree.

**Note, 2026-12-23, after the runs of set 8.** The entry above says that
the tables of set 7 stay in `gate-latency-w8-results.md` until the records
of set 8 replace them. Commit `53357c2ca1` (2026-12-23) replaced them.
`gate-latency-w8-results.md` now says where the records of set 7 are.

## Replacement after the fixes from the bot reviews, 2026-12-23 UTC

Set 8 measured arm B at `676452d9b4` (2026-12-23). Its tables stay in
`gate-latency-w8-results.md` until the records of set 9 replace them.
Four commits of 2026-12-23 change files under `scripts/validation/` after
that commit: `fdae262211`, `a4a4ab99f2`, `532e251dc9` and `87082c2063`.
They answer findings of the bot reviews of pull request 8376. That voids
set 8 under "What makes the numbers void" in `gate-latency-w8.md`.

This entry was committed before any run of set 9. It reads no run time
of that set, because none existed.

- Arm A uses `f3b07e2ca6816cb2bbd7fb8cbaeb36ec3fd78276` (2026-12-23),
  the `origin/main` commit that arm B contains.
- Arm B uses the commit that adds this entry.
- Both fixture branches per change class use the suffix `-set9`.

Keep the fixture edits, alternating order, sample sizes, load rules,
failure rules and percentile calculations. Both arms omit only
`push-ref-policy` from the jobs selected by the fixture. Report the real
push time separately in the pull request.

The two rules that set 8 applied for the first time apply again.

- The section "Arm B runs that fall back from the workers", with its
  note of 2026-12-20. The method names the file of set 8 for the copies
  of the `worker_pool` objects. The session of set 9 writes them to
  `gate-latency-w8/worker-pool-set9.json`, and the file of set 8 stays.
- The note of 2026-12-20 in "Method": both arms run with the headroom
  wait of at most 60 s.

The session runs the samples in the order of set 8: warm `python`, warm
`markdown`, warm `workflows`, cold `python`.

One of the four commits is expected to cost time, and the set is reported
whatever its figures are. From `fdae262211` the write-target scan of one
gate runs in the worker's own process when the gate runs in a pool worker.
In one unscored comparison on 2026-12-23 that gate took 13.24 s with 8
workers at `726d2f6936`, against 2.75 s at `88aa4c3078`. No set is made
again to get a better sample.

### Fixture bases for set 9, 2026-12-23 UTC

The local `origin/main` moved before the first run of set 9. Its reflog,
read on 2026-12-23, holds a move to `f4bba9ee56` at 23:29 UTC on
2026-12-23. The session started at 23:42 UTC on 2026-12-23 and was stopped
during its first run, the unscored warm run of arm A. No run of set 9 was
timed, and no record of that run is kept.

- Arm A uses `f4bba9ee56e4c8e915b31bddb3695272c20c97c9` (2026-12-23),
  the `origin/main` commit that arm B contains.
- Arm B uses the commit that adds this paragraph.
- Both arms use the suffix `-set9b`, to keep the unused branches intact.

The range `f3b07e2ca6..f4bba9ee56` is one commit of 2026-12-23. It changes
no file on the list of "What makes the numbers void". Every other value
and rule of the entry above stays.

Other work on this host can fetch during the session, and a fetch moves
the local `origin/main` for both arms. The session records the commit of
`origin/main` at the start of each run, and Results give each move.

**Note, 2026-12-24, after the runs of set 9.** The entry above says that
the tables of set 8 stay in `gate-latency-w8-results.md` until the records
of set 9 replace them. The commit that adds this note replaced them.
`gate-latency-w8-results.md` now says where the records of set 8 are, and
it gives the five moves of `origin/main` during the session.


## Replacement after the fixes to the stop of the pool, 2026-12-24 UTC

Set 9 measured arm B at `377dad4f3f` (2026-12-23). Its tables stay in
`gate-latency-w8-results.md` until the records of set 10 replace them.
Six commits of 2026-12-24 change files under `scripts/validation/` after
that commit: `6dad185a0c`, `269793b12d`, `87560923bb`, `f94adcd8f1`,
`da3920c059` and `379e69fab6`. The first three answer findings of the
review of this branch. The last three change comments and docstrings
after a merge of `origin/main`. That voids set 9 under "What makes the
numbers void" in `gate-latency-w8.md`.

This entry was committed before any run of set 10. It reads no run time
of that set, because none existed.

- Arm A uses `ebaf4a80d74752ee581c4b9fb6438c6d0facca4d` (2026-12-24),
  the `origin/main` commit that arm B contains.
- Arm B uses the commit that adds this entry.
- Both fixture branches per change class use the suffix `-set10`.

Keep the fixture edits, alternating order, sample sizes, load rules,
failure rules and percentile calculations. Both arms omit only
`push-ref-policy` from the jobs selected by the fixture. Report the real
push time separately in the pull request.

The rules that set 9 applied apply again.

- The section "Arm B runs that fall back from the workers", with its
  note of 2026-12-20. The session of set 10 writes the copies of the
  `worker_pool` objects to `gate-latency-w8/worker-pool-set10.json`, and
  the file of set 9 stays.
- The note of 2026-12-20 in "Method": both arms run with the headroom
  wait of at most 60 s.
- The session records the commit of `origin/main` at the start of each
  run, and Results give each move.

The session runs the samples in the order of set 9: warm `python`, warm
`markdown`, warm `workflows`, cold `python`.

The first three commits change only how the pool stops and how it
removes its directory. The set is reported whatever its figures are. No
set is made again to get a better sample.

Arm B contains four merges of `origin/main` of 2026-12-24, at
`8a5a3bd49c`, `3893593adc`, `41b03e9f48` and `ebaf4a80d7`. In the range
`5c149afb44..ebaf4a80d7` two commits of 2026-12-24 change files on the
list of "What makes the numbers void": `f9aa553759` and `3893593adc`.
Both arms hold those changes. The second merge had conflicts in
`scripts/validation/checks_common.py` and
`scripts/validation/checks_dash.py`. Its resolution keeps the fetch lock
of this branch around the base refresh of `3893593adc`, which retries
once after a timeout.

**Correction, 2026-12-24.** The entry of 2026-12-23 above says that four
commits "answer findings of the bot reviews of pull request 8376". Three
of them do. The fourth, `87082c2063` (2026-12-23), answers a finding of an
independent review of this branch, not of a bot review.

### Stop of the session of set 10 and how it continues, 2026-12-24 UTC

The session of set 10 started at 10:31 UTC on 2026-12-24 and stopped at
13:31 UTC under "Runs that do not exit 0" in `gate-latency-w8.md`: the
arm B run of pair 1 of the warm `workflows` sample did not exit 0. This
note was committed before any further run. It reads the exit codes, the
job names and the stop times of the two runs of that pair, and no time of
a run that reached the `pre-pr-validation` job.

- **What failed.** In both arms the job `security-suppression-policy`
  failed, and the hook ended after less than 1 s, before the
  `pre-pr-validation` job started. Run by hand in the arm B worktree at
  13:32 UTC, the job printed `ERROR: push validation requires complete Git
  history.` and named `.git/shallow` of the shared clone.
- **Cause.** The shared clone was shallow from 13:30:44 UTC, the time on
  its `.git/shallow` file, to about 13:33 UTC. That file is shared by every
  worktree of the clone. The process that wrote it was not found. Two other
  sessions on this host, in other worktrees, met the same error in the same
  minutes, and one of them ran `git fetch --unshallow origin`. A search of
  `lefthook.yml` and `scripts/validation/` in the tree of arm B finds no
  fetch with a depth limit that the hook runs. At 13:34 UTC
  `git rev-parse --is-shallow-repository` printed `false`, and the same job
  exited 0 in the arm B worktree.
- **The 62 runs before the stop stand.** They are the whole warm `python`
  sample, the whole warm `markdown` sample, and the unscored pair 0 of the
  warm `workflows` sample. Each exited 0.
- **Pair 1 of the warm `workflows` sample is kept in the records and is not
  scored.** Results list both runs with their numbers. Neither run enters
  any p50 or p95 figure of either arm, the every-run figures included: a
  run of under 1 s that never reached the measured job would make its arm
  look faster.
- **The warm `workflows` sample starts again whole.** Pair 2 is the
  unscored pair, and pairs 3 to 7 are the 5 scored pairs. The cold `python`
  sample follows, as registered. Every other rule of the entry above stays.
- **A second stop of an arm B run in this set is reported as a defect of
  the branch until a cause outside it is shown.** No run is dropped to get
  a better sample.

During the session the local `origin/main` moved from `bd693088fc` to
`f642ebf660`, both of 2026-12-24. In the range `ebaf4a80d7..f642ebf660`
five commits of 2026-12-24 change files on the list of "What makes the
numbers void": `bd7e536aee`, `a46e57e65b`, `0f4ed420ac`, `9612cb263a` and
`f642ebf660`. Neither arm holds them. Arm A stays at `ebaf4a80d7`, so both
arms measure the same base. Results give each move.

**Addition, 2026-12-24, before any further run.** The note above says that
the process that wrote `.git/shallow` was not found. It was found after
that commit. At 13:35 UTC the file was written again, and at 13:36 UTC a
session in another worktree of this clone ran
`scripts/ci/verify_dispatch_closure.py` for another pull request. That
script fetches the head of a pull request with a depth limit, and the
fetch writes `.git/shallow` of the shared clone. That session is not part
of this workstream, and this workstream does not stop it.

One start rule is added for the rest of the session. It reads no run time.

- A run starts only when `git rev-parse --is-shallow-repository` prints
  `false` in its worktree and the load rule holds, both at one check. The
  session waits 15 s at a time and stops after 1800 s.
- The driver record of each run holds the seconds waited for this rule and
  whether the clone was shallow at the end of the run. Results list every
  run that ended in a shallow clone.
- The clone can become shallow between the check and the first job of the
  hook. An arm B run that then does not exit 0 stops the session again,
  and the rule of the note above applies.

**Second stop, 2026-12-24, before any further run.** The session started
again at 13:37 UTC on 2026-12-24 and stopped at 14:00 UTC: the arm B run of
pair 5 of the warm `workflows` sample did not exit 0. This note reads the
exit code, the gate states and the start and end times of that run, and no
time of another run.

- **What failed.** The gate `Security Suppressions Diff` of the
  `pre-pr-validation` job failed. The other 137 gates had the states of a
  run that exits 0, and the `worker_pool` object held the three conditions.
- **Cause.** The run started at 13:58:55 UTC in a clone with complete
  history and ended at 14:00:29 UTC in a shallow one. The `.git/shallow`
  file carried the time 13:59:36 UTC. At 13:59:34 UTC the session in the
  other worktree started a command in the worktree where it runs
  `scripts/ci/verify_dispatch_closure.py`. Run by hand in the arm B
  worktree at 14:02 UTC, in the shallow clone, the policy check behind that
  gate printed `ERROR: push validation requires complete Git history.` and
  exited 2. This workstream then ran `git fetch --unshallow origin`.
- **Pair 5 is kept in the records and is not scored.** Its arm A run
  exited 0. Neither run enters any p50 or p95 figure of either arm.
  Results list both runs with their numbers.
- **The sample continues.** Pairs 3 and 4 stand. Pair 2 stays the unscored
  pair. The session runs new pairs from pair 6 until 5 scored pairs are
  whole, then the cold `python` sample.
- **A third stop ends the attempt.** The workstream then reports that the
  set cannot be made on this host while that session runs, and it starts no
  further run without a new entry here.

**Note, 2026-12-24, after the runs of set 10.** The registration above says
that the tables of set 9 stay in `gate-latency-w8-results.md` until the
records of set 10 replace them. The commit that adds this note replaced
them. The session ended at 14:34 UTC on 2026-12-24 with no third stop.
`gate-latency-w8-results.md` gives the two stops, the three discarded
pairs and the moves of `origin/main`. Its last move in the session went to
`408fc3c7ef` (2026-12-24), and the range `ebaf4a80d7..408fc3c7ef` holds a
sixth commit of 2026-12-24 under the paths of the void rule,
`1e51b5ec4b`. Neither arm holds it.

## Replacement after the fixes to the refresh timeout in the pool, 2026-12-24 UTC

Set 10 measured arm B at `ce39d5d9ea` (2026-12-24). Its tables stay in
`gate-latency-w8-results.md` until the records of set 11 replace them.
Four commits of 2026-12-24 change files under `scripts/validation/` after
that commit: `3ad671e060`, `0f0c5758a6`, `c2726cf9d0` and `f13fea5cdb`.
The first three answer findings of an independent review of this branch:
a pool worker now treats a base refresh that times out as the serial run
does. The fourth changes two docstrings. That voids set 10 under "What
makes the numbers void" in `gate-latency-w8.md`.

This entry was committed before any run of set 11. It reads no run time
of that set, because none existed.

- Arm A uses `1ccf63a751de1672c41c5fd362656e9f6d82cbc5` (2026-12-24),
  the `origin/main` commit that arm B contains.
- Arm B uses `eaebb3abf6667f94a0a520764dfaaee039b78b62` (2026-12-24). The
  two reviews of the code read that commit before this entry was written,
  and neither asked for a change. The commit that adds this entry comes
  after it and changes only this file.
- Both fixture branches per change class use the suffix `-set11`.

Keep the fixture edits, alternating order, sample sizes, load rules,
failure rules and percentile calculations. Both arms omit only
`push-ref-policy` from the jobs selected by the fixture. Report the real
push time separately in the pull request.

The rules that set 10 applied apply again.

- The section "Arm B runs that fall back from the workers", with its
  note of 2026-12-20. The session of set 11 writes the copies of the
  `worker_pool` objects to `gate-latency-w8/worker-pool-set11.json`, and
  the files of the earlier sets stay.
- The note of 2026-12-20 in "Method": both arms run with the headroom
  wait of at most 60 s.
- The start rule that the session of set 10 added: a run starts only when
  `git rev-parse --is-shallow-repository` prints `false` in its worktree
  and the load rule holds, both at one check.
- The session records the commit of `origin/main` at the start of each
  run, and Results give each move.

One rule changes, and it reads no run time. Under "Load" the session stops
after 1800 s of waiting for the start rule. In this set the session does
not stop there. It records the time, the load figures and the processes
that use the most CPU, and it starts the wait again. The limits stay:
a run starts only at or under 16.0, and a pair is discarded above 32.0.
Results list every wait that ran out. The 1-minute load average was 19.46
at 21:10 UTC on 2026-12-24, before the session, and part of it came from
work of other threads on this host that this workstream does not stop.

The session runs the samples in the order of set 10: warm `python`, warm
`markdown`, warm `workflows`, cold `python`.

The set is reported whatever its figures are. No set is made again to get
a better sample. If the arm B p95 of the warm `python` sample is above
120 s, Results say that the target is not met.

Arm B contains five merges of `origin/main` of 2026-12-24. The fifth,
`ff70294297`, merged `1ccf63a751`. In the range `ebaf4a80d7..1ccf63a751`
seven commits of 2026-12-24 change files on the list of "What makes the
numbers void": `bd7e536aee`, `a46e57e65b`, `0f4ed420ac`, `9612cb263a`,
`f642ebf660`, `1e51b5ec4b` and `bf93fc4281`. Both arms hold those
changes.

**Note, 2026-12-25, the session of set 11 was stopped and resumed.** This
note was committed before the resume. The session started at 21:13:46 UTC
on 2026-12-24. It ended without its end line between 01:11:39 and 01:14:44
UTC on 2026-12-25, when the agent run that started it failed. The cause is
the host tool, not a run of the hook. Python pairs 1 to 19 have both
records. Pair 20 has no output file of either arm, so no figure of it was
seen. The `markdown`, `workflows` and cold `python` samples did not start.

The resume runs the same `session11.py` with the same arms, order, sample
sizes and rules. The driver keeps each recorded run and does not repeat
it, so it goes on at pair 20. The person who resumes it read the wall
times in the session log before the resume. No run is dropped or made
again because of them. Results state the gap between pairs 19 and 20.

### Stop of the session of set 11 and how it continues, 2026-12-25 UTC

The session of set 11 stopped at 02:49 UTC on 2026-12-25 under "Runs that do
not exit 0" in `gate-latency-w8.md`: the arm B run of pair 1 of the warm
`workflows` sample exited 1. This note was committed before any further run.
Its author read the job times and wall clocks of pairs 0 and 1 of that sample,
and the wall clocks in the session log. No rule below uses a run time.

- **What failed.** The job `workflow-local-run` failed after 1.39 s. The other
  jobs passed. `pre-pr-validation` exited 0, and the `worker_pool` object held
  the three conditions. The job is in the same parallel group as
  `pre-pr-validation`. The instrument does not save hook output, so the error
  text is lost.
- **Cause: not found.** This stop is unexplained. It is not shown to come from
  outside the branch, and Results list it so.
- **What was checked.** The branch does not change `git_hook_policy.py` or
  `run_workflow_local_test.py` between arm A and arm B. The job gets one file,
  `.github/workflows/pytest.yml`. No crash report, no move of `origin/main` and
  no shallow clone was found for the time of the run.
- **What was run on 2026-12-25 in the arm B worktree to repeat it.** The job
  alone, 123 times. The job 281 times beside one whole hook. The job 1,320
  times, 8 at once, beside one `pre_pr.py --jobs 8`. All exited 0, and so did
  the hook and `pre_pr.py`. A forced `actionlint` failure took 0.5 s. None of
  these is a scored run.
- **The runs before the stop stand.** They are the whole warm `python` sample,
  the whole warm `markdown` sample, and the unscored pair 0 of the warm
  `workflows` sample.
- **Pair 1 is kept in the records and is not scored.** Results list both runs
  with their numbers.
- **The warm `workflows` sample starts again whole.** Pair 2 is the unscored
  pair, and pairs 3 to 7 are the 5 scored pairs. The cold `python` sample
  follows, as registered. Every other rule stays.
- **One addition to the driver.** After an arm B run that does not exit 0, the
  session runs `workflow-local` once by hand and saves its output, the state of
  the clone and the times of its ref files. It then stops. This happens after
  the measured run and changes no figure.
- **A second unexplained stop ends the attempt.** The workstream then reports
  the failure as a defect of the branch and starts no further run without a new
  entry here.

### Second interruption of the session of set 11, 2026-12-25 UTC

The session stopped at 23:02:17 UTC on 2026-12-25 with no end line. The
journal of the host shows that the user service manager stopped the service
then, and that the manager started again at 23:25:16 UTC. The cause is the
host, not a run of the hook. The rule on a second unexplained stop does not
apply.

The warm `workflows` sample was complete at 22:43:48 UTC. Pairs 1 and 2 of the
cold `python` sample have both records. The arm A run of pair 3 was in
progress and left no record, so no figure of it was seen. Its partial cache
folder is moved out of the way, not used.

The resume runs only the cold `python` sample with the same driver and rules.
The driver keeps each recorded run, so it runs pair 3. The person who resumes
it read the wall times in the session log before the resume. No run is
dropped or made again because of them.

**Note, 2026-12-26, after the runs of set 11.** The registration above says
that the tables of set 10 stay in `gate-latency-w8-results.md` until the
records of set 11 replace them. The commit that adds this note replaced
them. The session ended at 23:36 UTC on 2026-12-25 with no second stop of an
arm B run. `gate-latency-w8-results.md` gives the unexplained stop, the arm A
run that failed, the ten discarded pairs and every wait that ran out. The
last move of `origin/main` in the session went to `d2b3e8151d` (2026-12-25).
In the range `1ccf63a751..d2b3e8151d` six commits change files under the
paths of the void rule: `262689f336`, `e5c80c3944`, `770a194f63`,
`342ed3e9d7` and `73fb79823f` of 2026-12-24, and `026d9f4bd5` of 2026-12-25.
Neither arm holds them. After the runs, the merge `4ff50caabd` (2026-12-26 UTC)
brought `1ccf63a751..02fa0f5af1` into the branch, and
`gate-latency-w8-results.md` names its nine commits and 18 files on the list.

The replacement pairs ran at the end of their own sample. The method asks for
the end of the session, and the registration above names no change, so this is
a departure from the method. Set 10 did the same.
