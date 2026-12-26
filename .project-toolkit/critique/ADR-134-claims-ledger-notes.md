# ADR-134 claims ledger notes, 2026-12-21 to 2026-12-24

These six sections stood in `.project-toolkit/critique/ADR-134-claims-ledger.md` until 2026-12-26. No sentence changed in the move. "This ledger", "above" and "the first table" in them mean that file, and "the record" means `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`.

## Amendment of 2026-12-21

The 18 rows from "Set 1 is void" to the row "No set after set 7 exists" cover the amendment of 2026-12-21 in the record. The commands of the first 13 ran on 2026-12-21 UTC in the working tree on top of head `859e48912f` (2026-12-21 UTC), those of the next 4 on 2026-12-22 UTC on top of head `e0c1381dbd` (2026-12-22 UTC), after round 1 of the second debate, and that of the last row on 2026-12-23 UTC on top of the same head, after the critic asked for it in the confirmation of round 2. The amendment and this ledger were uncommitted each time. On 2026-12-23 UTC at `e0c1381dbd` (2026-12-22 UTC), 90 of the 91 rows of this ledger gave their recorded result again; the row that holds two commands in one cell does not parse as one command.

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: the 18 rows, 13 on 2026-12-21, 4 on 2026-12-22, and 1 on 2026-12-23 |
| Documentation accuracy | VERIFIED on 2026-12-21: the amendment makes one behavior claim (with one CPU no pool opens), and the row for it reads `pre_pr_jobs.requested_jobs` and `pre_pr_pool.open_gate_pool` |
| Self-consistency | VERIFIED on 2026-12-21: the amendment changes no Decision item, keeps the Negative line on hosts with fewer than 8 CPUs, and its CPU-limited runs meet no re-evaluation trigger |
| Refuting seat (`analyst`, Haiku) | 5 findings on 2026-12-21, all applied: set 3 fixed the runner and not the pool, the change after set 2 followed two failed count checks, one sentence on the order of review and runs had no tracked source and is removed, the line on small hosts is reworded, and the ADR-132 row no longer says "the same" comment. 5 rows that need git were UNAVAILABLE to the seat, which has no shell |
| ADR review hand-off | `.project-toolkit/critique/ADR-134-debate-log-2.md`: consensus in round 2 on 2026-12-22, confirmed on the final text on 2026-12-23 |

## Correction of 2026-12-23

The 8 rows from "At `28c13069fa`, 14 commits of type `fix`" to "`35c6cb33ce` is dated 2026-12-18 in UTC" cover the correction of 2026-12-23 in the record. Their commands ran on 2026-12-23 UTC in the working tree on top of head `d9d5863504` (2026-12-23 UTC), with the correction and this ledger uncommitted. On the same day and head, 98 of the 99 rows of this ledger gave their recorded result again; the row that holds two commands in one cell does not parse as one command.

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: the 8 rows, on 2026-12-23 |
| Documentation accuracy | VERIFIED on 2026-12-23: the correction makes no claim about what code does. It states counts, dates and what three commits changed, and each has a row |
| Self-consistency | VERIFIED on 2026-12-23: the correction changes no Decision item, and the corrected Negative line agrees with the amendment that it points to |
| Refuting seat (`analyst`, Haiku) | 2 findings on 2026-12-23, both applied: the draft said each of three commits "fixed pool code after a review round found a defect", which no row checked, and one clause on file reads had no evidence. The seat read the 5 rows that existed then; 3 rows came later: 1 from the seat and 2 from the debate. 3 rows that need git were UNAVAILABLE to the seat, which has no shell, and it checked 1 row in part |
| ADR review hand-off | `.project-toolkit/critique/ADR-134-debate-log-3.md` |

## Amendment of 2026-12-23, timing set 8

The 31 rows from "Arm B of set 8 is `676452d9b4`" to the row "The job is the first row of each of the 3 stage tables of set 8" cover the amendment "Amendment 2026-12-23, timing set 8" in the record. Their commands ran on 2026-12-23 UTC in the working tree on top of head `676452d9b4` (2026-12-23 UTC), with the amendment, the records of set 8 and this ledger uncommitted. The row of 2026-12-20 for the share of the job reads the stage record, which now holds set 8: its command gives 80% 80% 82% on 2026-12-23, and the result recorded in that row, 81% 80% 83%, is that of set 7. The row "No set after set 7 exists" is a dated absence of 2026-12-23 at `e0c1381dbd`: its search now finds set 8 in the record and in the metrics files. The last 9 of the 31 rows came after round 1 of the debate and cover the sentences that round added.

The 9 rows after those 31, to "The hook runs the job after the fast stage and without `--quick`", cover the sentences that rounds 1 and 2 of the fifth debate changed: in the record, what `gates_run_in_caller` lists, which rows the pool is not offered, and the line of `## Status` that names the fifth debate log; in `.project-toolkit/metrics/gate-latency-w8-results.md`, the three records of set 7. Their commands ran on 2026-12-23 UTC in the working tree on top of head `0ff999d171` (2026-12-23 UTC), with the record, this ledger and three metrics files uncommitted. Round 1 also changed two claims of the 31 rows to say what their commands show: the row for the 36 arm B runs now reads "an empty `gates_run_in_caller`", and the row for the first row of the stage tables no longer says how the tables are sorted, which the row after the 31 with the descending order now checks.

On 2026-12-23 UTC in the same working tree, 131 of the 139 rows of this ledger gave their recorded result again. The row that holds two commands in one cell does not parse as one command. Of the other 7 rows, 5 read text that commit `53357c2ca1` (2026-12-23 UTC) replaced with the records of set 8, and 2 are dated absences whose search now finds set 8, which `676452d9b4` (2026-12-23 UTC) registered and `53357c2ca1` recorded. The two rows named above are among the 7. In a checkout of `86d7ce7238` (2026-12-23 UTC), the last reviewed commit before the records of set 8, 98 of the 99 rows of the ledger at that commit gave their recorded result, these 7 included. An eighth row, "Set 7 is void: `35c6cb33ce` changed `scripts/validation/` after the measured commit", read a sentence that `53357c2ca1` removed from `.project-toolkit/metrics/gate-latency-w8-results.md`. The sentence is in that file again, and the row is one of the 131.

| The claim of the row starts | Its command gives on 2026-12-23 | Where the claim stands on 2026-12-23 |
|---|---|---|
| "The job is 80% or more of the summed job times" | 80% 80% 82%, the shares of set 8 | The recorded 81% 80% 83% is that of set 7. The paragraph "The share of the job" of the amendment of 2026-12-23 in the record gives the shares of set 8 and says that the Context sentence holds for set 7 |
| "The stage record is dated 2026-12-18" | absent | `.project-toolkit/metrics/gate-latency-w8-stages.md` now opens with the eighth set of 2026-12-23. The same paragraph of the amendment dates the Context figure to set 7 |
| "At `bd57d1fac5` the job took 139.8 s in one process" | the two table rows of the comparison at `676452d9b4`: 165.9 and 30.8 | The paragraph "The earlier comparison at `bd57d1fac5`" of `.project-toolkit/metrics/gate-latency-w8-proofs.md`, and `.project-toolkit/metrics/gate-latency-w8/pre-pr-one-process-against-workers-bd57d1fac5.json` |
| "The temporary worktree check examined 3,138 entries" | 0 | The same paragraph of the proofs file, which now reads "examined 3,138 and 3,141 entries" |
| "`bd57d1fac5` is the commit that set 7 measured" | 0 0 | "Scope of the measurements" in `.project-toolkit/metrics/gate-latency-w8-results.md`, and the entry of 2026-12-23 in `.project-toolkit/metrics/gate-latency-w8-set-2.md` |
| "No set after set 7 exists at `e0c1381dbd`" | hits for set 8, and 1 tracked file | A dated absence. Set 8 exists since `676452d9b4` (2026-12-23 UTC) |
| "No timing set ran after set 7" | hits for set 8, and 1 tracked file | A dated absence at `d9d5863504` (2026-12-23 UTC). Set 8 exists since `676452d9b4` (2026-12-23 UTC) |

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: the 31 rows and the 9 rows after them, on 2026-12-23. The paragraph above gives the rerun of all 139 rows and the table gives the 7 that an older record no longer answers |
| Documentation accuracy | VERIFIED on 2026-12-23: the amendment makes two claims about what code does, both added in round 1 of the fifth debate: what `gates_run_in_caller` lists, and which rows the runner offers the pool. The rows for them read `PoolUse.summary` and `started_gates` in `scripts/validation/pre_pr_jobs.py`, and `skip_reason` in `scripts/validation/pre_pr_sequence.py`. Its other statements are times, counts, dates and ancestry, and each has a row. The rule that a later change under `scripts/validation/` makes a set void is the method's, section "What makes the numbers void" |
| Self-consistency | VERIFIED on 2026-12-23: the amendment changes no Decision item. Set 8 and the third comparison meet no re-evaluation trigger. Trigger 1: the third comparison shows no verdict difference. Trigger 3: all 36 arm B runs exited 0, so none failed on the pool deadline. Trigger 4: the arm B p95 of 63.3 s in the warm Python sample is under 120 s, and the longest arm B run of any sample took 90.3 s. Trigger 2: `REWRITES_THE_TREE` holds one gate, and all 36 arm B runs used 8 workers, so no entry of the writers test kept a run serial in the hook. Trigger 5: the host has 48 CPUs. Trigger 6: the set ran on Linux, and the amendment records no need of a contributor on macOS or Windows. The Positive line on times and the Negative line on hosts with fewer than 8 CPUs stand |
| Refuting seat (`analyst`, Haiku) | 3 findings on 2026-12-23, before the debate, all applied: "79.8% before rounding" misstated a figure rounded to one decimal place, the ledger said what an older row "gave" with no source in the tree, and the amendment did not say that arm A is the serial arm. The seat also named the debate log that did not exist yet, and a difference between the date of `bd57d1fac5` (2026-12-17) and the date of its runs (2026-12-18), which is no conflict. 4 rows that need git were UNAVAILABLE to the seat, which has no shell; their commands ran in this session |
| ADR review hand-off | `.project-toolkit/critique/ADR-134-debate-log-4.md`: consensus in round 2 on 2026-12-23. `.project-toolkit/critique/ADR-134-debate-log-5.md` covers the three changes that followed those votes and the rerun of all rows |

## Amendment of 2026-12-24, timing set 9

The 43 rows from "The amendment of 2026-12-23 says that a later change" to "The amendment of 2026-12-23 now opens with" cover the amendment "Amendment 2026-12-24, timing set 9" in the record and the paragraph of `## Status` that names the sixth debate log. Their commands ran on 2026-12-24 UTC in the working tree on top of head `cdc4bdacdb` (2026-12-24 UTC), with the record and this ledger uncommitted. The last 9 of the 43 cover the sentences that round 1 of the sixth debate added.

On 2026-12-24 UTC the commands of 21 older rows changed, and no recorded result changed except one. Set 9 and its commits changed what 20 of those rows read, so each command now reads the revision that its claim describes: `86d7ce7238` (2026-12-23) for 5 rows on set 7, `377dad4f3f` (2026-12-23) or a record with `676452d9b4` in its name for 13 rows, 12 on set 8 and 1 on the end of set 7, and `e0c1381dbd` (2026-12-22 UTC) and `d9d5863504` (2026-12-23 UTC) for the 2 dated absences. The row that held two commands in one cell now holds them as one command, and its result is written as that command prints it. After those changes all 182 rows of the first table gave their recorded result on 2026-12-24 UTC. The table of 7 rows in the section above describes 2026-12-23 and is kept as written.

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: the 43 rows, and the rerun of all 182 rows, on 2026-12-24 |
| Documentation accuracy | VERIFIED on 2026-12-24: the amendment makes seven claims about what code does: the in-process scan, the child record, the order of the close, the rename and its fallback, the branch for a shutdown thread that did not start, and what the comment in `GatePool.close` says of the stop call. Each has a row that reads the code |
| Self-consistency | VERIFIED on 2026-12-24: the amendment changes no Decision item. Trigger 1: the fourth comparison shows no verdict difference. Trigger 2: no gate joined `REWRITES_THE_TREE`. Trigger 3: all 36 arm B runs exited 0. Trigger 4: the warm p95 of arm B is 67.5 s. Triggers 5 and 6: no such host and no such request in the records. The cost of `fdae262211` agrees with the Negative line on per-gate times under contention |
| Refuting seat (`analyst`, Haiku) | 4 findings on 2026-12-24, all applied: "four comparisons on 2026-12-24" misdated three of them, the sentence on the triggers did not say which arm the fourth reads, the branch of `GatePool.close` is for the shutdown thread and not a watch thread, and "as in set 8" had no source named. The seat has no shell, so the rows that need git were UNAVAILABLE to it |
| ADR review hand-off | `.project-toolkit/critique/ADR-134-debate-log-6.md`: consensus in round 2 on 2026-12-24, both seats Accept. The findings of both rounds are applied in the record |

## Move of 2026-12-24, the amendments of 2026-12-21 and 2026-12-23

The gate set at `29d341f4f8` (2026-12-24 UTC) failed in the ADR lifecycle check: with the amendment of 2026-12-24 the record held 586 lines against its 500-line cap. The full text of the amendments of 2026-12-21 and 2026-12-23 moved to `.project-toolkit/analysis/ADR-134-amendments-2026-12-21-and-2026-12-23.md`, and the record keeps a short form of each. No sentence changed in the move.

The rows from "The two sections of the analysis file hold" to "The record held 586 lines" cover the move. They were 6 rows on 2026-12-24 and are 5 since 2026-12-26, when the row on the line count went. Their commands ran on 2026-12-24 UTC in the working tree on top of head `29d341f4f8` (2026-12-24 UTC), with the record, the analysis file and this ledger uncommitted. Four older rows quote sentences of the moved text, and their commands now read the analysis file: the two rows on what the amendment of 2026-12-21 says, the row on what the amendment of 2026-12-23 says of a later change, and the row on the 7 void sets of the table. No recorded result changed. After those changes all 188 rows of the first table gave their recorded result on 2026-12-24 UTC.

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: the 6 rows, and the rerun of all 188 rows, on 2026-12-24 |
| Documentation accuracy | VERIFIED on 2026-12-24: the move adds no claim about what code does. Each figure of the two short forms has a row that reads the moved text |
| Self-consistency | VERIFIED on 2026-12-24: the move changes no Decision item and no Consequences line. The lines of Consequences that name the amendment of 2026-12-21 still name a heading of the record, and the short form under that heading names the file |
| Refuting seat (`analyst`, Haiku) | 7 findings on 2026-12-24. 5 applied: the header of the analysis file said that debate logs 2 and 3 both reviewed the amendment of 2026-12-21 and that debate log 6 reviewed two sentences only; a cell of this table said that a heading names the file; the row on the headings counted the heading of 2026-12-24 too; the 586 lines had no row. 1 not applied: the seat read the command of the row on the 7 void sets as it stands in the table cell, where each pipe of a command carries an escape that the ledger tool removes before it runs the command. 1 was the absence of debate log 7, which was written after round 1. The seat has no shell, so the row that needs git was UNAVAILABLE to it |
| ADR review hand-off | `.project-toolkit/critique/ADR-134-debate-log-7.md`: consensus in round 1 on 2026-12-24, both seats Accept. 4 P2 edits followed the votes, and no seat reread them |

## Review of 2026-12-24 of the edits that followed the votes of debates 6 and 7

Debate logs 6 and 7 each closed by consensus with edits to the record that no seat reread: three after round 2 of debate 6 and four after round 1 of debate 7. The protocol says that a later edit to the record starts a new debate in a new log. `.project-toolkit/critique/ADR-134-debate-log-8.md` is that debate. It reads the final text of the record, the analysis file, this ledger and both logs. The one edit to the record made for it is the sentence of `## Status` that names it, and the row "The Status of the record names the eighth debate log" checks that sentence. The row on the line count now gives 494. On 2026-12-24 UTC all 189 rows of the first table gave their recorded result in the working tree on top of head `b74a4a7486` (2026-12-24 UTC).

| Gate | Result |
|---|---|
| Claims ledger | VERIFIED: the 1 row, and the rerun of all 189 rows, on 2026-12-24 |
| ADR review hand-off | `.project-toolkit/critique/ADR-134-debate-log-8.md`: consensus in round 1 on 2026-12-24, both seats Accept, no P0 and no P1. No edit followed the votes |
