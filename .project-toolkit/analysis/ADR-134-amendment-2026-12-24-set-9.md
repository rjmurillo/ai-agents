# ADR-134 Amendment of 2026-12-24: Timing Set 9

This file holds the text of one amendment to
`.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`. The ADR
keeps the decisions, a short form of this amendment, and the amendment that
gives timing sets 10 and 11. This file keeps the full text, so the ADR stays under its
500-line cap. The section stands as it stood in the ADR at `a1d86a5b47`
(2026-12-24). No sentence changed in the move. "Above" and "below" in it point
into the ADR.

The reviews are under `.project-toolkit/critique/`. `ADR-134-debate-log-6.md`
reviewed this amendment while it sat in the ADR, and `ADR-134-debate-log-8.md`
reviewed the edits that followed its votes. `ADR-134-debate-log-9.md` reviewed
the move. Set 9 is void since 2026-12-24, and the ADR says why.

The row on `87082c2063` (2026-12-23) names one limit of the rename. Two more
exist. The watch thread of a worker looks only for the first name of the
directory, every 0.2 s. A child of a gate that makes the directory again with
its parents inside that time hides the stop from the thread. Also, a write
after the last removal of the renamed tree leaves a part of that tree in the
temp root. `6dad185a0c` and `269793b12d` (2026-12-24) made that second case
smaller and did not close it.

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
80%. The full text of the amendment of 2026-12-23 gives the same 79.8% for
set 8. The job is
the largest stage of arm A in all three.
