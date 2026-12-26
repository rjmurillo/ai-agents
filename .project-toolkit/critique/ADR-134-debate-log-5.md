# ADR Debate Log: ADR-134, the edits that followed the votes of debate 4

## Summary

- **Rounds**: 3 of 10
- **Prior debate log**: [ADR-134-debate-log-4.md](ADR-134-debate-log-4.md)
- **Outcome**: Consensus in round 3: critic Accept, architect Disagree-and-Commit. The one P1 of round 3 was a sentence of this log, and it is corrected here. No edit to the record, the ledger or a metrics file followed the votes of round 3.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-134-claims-ledger.md`, section "Amendment of 2026-12-23, timing set 8": the 31 rows of the amendment, the 9 rows after them, and the rerun of all 139 rows on 2026-12-23
- **ADR**: `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The text is prose and metadata. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the amendment also ran the debate and applied the edits. Each seat ran in a context of its own on the `sonnet` model, read the working tree, and returned its review as text. Round 2 used two new contexts. Their brief named the draft of this log, which lists each change that followed round 1 and each finding not applied. Round 3 used two more new contexts with a brief of the same kind.

## Scope

Debate 4 closed by consensus on 2026-12-23 UTC. Its log says that three edits followed the votes of round 2, and that the seats did not reread those edits or the log. The protocol says that any later edit to the record starts a new debate in a new log. This is that debate.

This debate reads those three edits. It also reads the fixes for four more points that a review of the branch at `0ff999d171` (2026-12-23 UTC) then counted:

- The amendment of 2026-12-21 names `.project-toolkit/metrics/gate-latency-w8-results.md` as the source for set 7, and commit `53357c2ca1` (2026-12-23 UTC) removed the text on set 7 from that file. The file now says again that set 7 is void, which commit did it, and where the records of set 7 are.
- Debate log 4 says of the ledger: "It now names two." Two is the count of older rows that the ledger named then. On 2026-12-23 at `0ff999d171`, 7 older rows return a new result, and an eighth did until the sentence on set 7 came back. The ledger section now holds the rerun of all rows and a table of the 7. Log 4 is closed and is not edited.
- `.project-toolkit/metrics/gate-latency-w8-set-2.md` kept `status: draft` with no sentence on why. It now says that the field does not show whether a set stands. A dated note at its end says that the records of set 8 replaced the tables of set 7.
- In `.project-toolkit/metrics/gate-latency-w8/worker-pool-set8.json` the 33 warm entries carried `"sample": "scored"`, the 3 unscored first pairs among them. The 33 now carry `"sample": "warm"`. No other value changed.

The `adr-generator` skill was loaded before the edits. The record itself changed only inside rounds 1 and 2 of this debate.

## Round 1 Summary (2026-12-23 UTC)

Each seat read the working tree on top of head `0ff999d171` (2026-12-23 UTC), with the ledger and three metrics files uncommitted and the record as committed.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 7 |
| critic | Disagree-and-Commit, Accept once P1-1 is fixed | 0 | 1 | 5 |

Each seat reran the ledger and got 8 of 130 rows with a new result: the row that does not parse, and the 7 rows of the new table. Each ran the two commands of that row by hand and got its recorded result. Both found the paragraph on set 7, the two notes of the set-2 file and the change of the worker record true. Neither seat ran the ledger at `86d7ce7238`: the brief did not allow a checkout. The writer ran it in a second worktree on 2026-12-23 and got 98 of 99 rows.

### Changes after the votes

- "No gate run in the caller" said more than the field shows (critic P1-1). `gates_run_in_caller` lists only gates that the pool was offered. The amendment now reads "an empty `gates_run_in_caller`: no gate that the pool was offered ran in the caller", and the ledger row for the 36 runs uses the same words.
- The 6 rows outside the pool were unnamed (critic P2-5, the first half of architect P2-4, and the second recommendation of debate 4). The amendment now says that the worker record holds no gate name, that the runner offers the pool no row that it skips before the pool opens, and that the comparison at the same commit holds 6 such rows: 4 with the reason `policy.already_run` and 2 with `policy.ci_owned`. The amendment gives the 6 rows by reason. The comparison record holds their names. Four new ledger rows cover those sentences, and a fifth covers what `gates_run_in_caller` lists.
- The ledger row for the first row of the stage tables kept the clause on how the tables are sorted, which its command does not show (architect P2-2, critic P2-2). The clause is gone, and a new row checks that the arm A p50 of the named stages is in descending order in all 3 tables.
- The Self-consistency row gave thin facts for triggers 2, 4 and 6 (architect P2-3, critic P2-1). It now gives the 8 workers of all 36 runs for trigger 2, the 90.3 s of the longest arm B run for trigger 4, and says for trigger 6 that the amendment records no need of a contributor on macOS or Windows.
- The Claims ledger gate still read "the 31 rows" beside a rerun with 8 new results (architect P2-1). It now names the 31 rows, the 7 new rows and the rerun.
- "The other 7 rows read text that commit `53357c2ca1` replaced" was exact for 5 of the 7 (critic P2-3). The paragraph now says that 2 of the 7 are dated absences whose search finds set 8.
- `86d7ce7238` had no date in the results file (architect P2-6). It now has one.
- The sentence on `status` covered one of the draft W8 metrics files (architect P2-7). It now names all six.
- The `## Status` of the record named debate log 4 alone (the second half of architect P2-4). It now names this log, and one ledger row checks it.
- After these changes the ledger held 137 rows on 2026-12-23, on top of `0ff999d171` (2026-12-23 UTC), and 129 of them gave their recorded result again.

### Not applied

- Commands that read the 5 overtaken rows from `86d7ce7238` (critic P2-4). Each of the last 200 first-parent commits of `origin/main` at `16a0f69152` (2026-12-23 UTC) has one parent, so a pull request lands there as one commit and `86d7ce7238` (2026-12-23 UTC) will not be an ancestor of `main`. A command that needs it fails in a clone that holds `main` alone. The table says in words where each claim stands.
- Two rows for the row that holds two commands in one cell (architect P2-5). Three sections of the ledger name that row as the one that does not parse, and each seat ran its two commands by hand.
- A new sentence in the amendment of 2026-12-21 for the source of set 7 (architect, noted with no action). The results file holds the statement again, so the sentence is true as written.

## Round 2 Summary (2026-12-23 UTC)

Two new seats read the working tree on top of head `0ff999d171` (2026-12-23 UTC), with the record, the ledger, the draft of this log and three metrics files uncommitted.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Disagree-and-Commit, Accept once P1-1 is fixed | 0 | 1 | 9 |
| critic | Disagree-and-Commit, Accept once N1 is fixed | 0 | 1 | 5 |

Each seat found every change of round 1 applied as this log says, and each reason under "Not applied" true. Each reran the ledger and got 8 of 137 rows with a new result: the row that does not parse and the 7 rows of the table. Neither seat ran the ledger at `86d7ce7238`.

### Changes after the votes

- The Documentation accuracy gate of the ledger said that the amendment makes no claim about what code does (architect P1-1). Round 1 added two such claims. The gate now names both and the code that their rows read.
- "Two records of set 7 stay in the tree" was false (critic N1): a third, `selection-regression-set7.json`, is tracked. The results file now names the three tracked records that carry set 7 or its commit in their name, and one new ledger row lists them.
- The table cell for the share of the job said that a paragraph of the amendment "gives both" (architect P2-1). The paragraph gives the shares of set 8 and says that the Context sentence holds for set 7. The cell now says that.
- The two sentences of the amendment on what code does named no code, and the sentence on the 6 rows named no record (architect P2-7, critic N3). The amendment now names `PoolUse.summary` and `started_gates` in `scripts/validation/pre_pr_jobs.py` and the comparison record, and says that the 6 is also 138 less 132.
- "Holds counts and no gate name" was loose (architect P2-8). The amendment now says that the record holds two counts and an empty list for each run.
- The ledger row on the two skip reasons claimed more than its command shows (critic N2, architect P2-7). Its claim now says what `skip_reason` returns, and one new row checks that the hook sets `AI_AGENTS_PRE_PR_FAST_STAGE_RAN` and passes no `--quick`.
- Four sentences of this log were inexact (architect P2-4, P2-5 and P2-6, critic N6, and the critic's count of the new rows): the cite of architect P2-4 for two changes, the brief of round 2, the 33 warm entries, and "Five new ledger rows". Each is reworded above.
- The Claims ledger gate of the ledger named "the 31 rows, the 7 new rows". With the two new rows of this round it names "the 31 rows and the 9 rows after them", and the ledger has a paragraph on those 9 rows.
- The ledger holds 139 rows on 2026-12-23. On that day, on top of `0ff999d171` (2026-12-23 UTC), 131 of them gave their recorded result again.

### Noted, with no change

- `git show 86d7ce7238:...` in the results file works only in a clone that holds the commits of the branch (architect P2-2, critic N4). The sentence says so. The tables of set 7 can be read only while that commit can.
- The fact for trigger 6 is what the amendment itself records (critic N5). No issue tracker was searched for a contributor on macOS or Windows.
- The amendment gives the 6 rows by reason and not by gate name (architect P2-3). The comparison record that it now cites holds the names.
- This log says that the `adr-generator` skill was loaded before the edits (architect P2-6). The tree cannot show that. It is the writer's statement.
- `.serena/project.yml` shows as changed in the working tree (architect P2-9). It is no part of this change and stays out of the commit.

## Round 3 Summary (2026-12-23 UTC)

Two more new seats read the working tree on top of head `0ff999d171` (2026-12-23 UTC), with the record, the ledger, the draft of this log and three metrics files uncommitted.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Disagree-and-Commit | 0 | 1 | 8 |
| critic | Accept | 0 | 0 | 5 |

Each seat found every change of round 2 applied as this log says, and each reason under "Not applied" and "Noted, with no change" true. Each reran the ledger and got 8 of 139 rows with a new result: the row that does not parse and the 7 rows of the table. The architect found the record, the ledger and the metrics text true against every source it read. The critic found no false sentence. Neither seat ran the ledger at `86d7ce7238`.

### Changes after the votes

Four changes to this log, and no other text:

- The Scope said that the record changed only inside round 1 (architect P1-1). Round 2 changed it too. The sentence now names rounds 1 and 2.
- The round 2 list said "Three sentences" before four items (architect P2-1). It now says four.
- The Scope named the three edits of debate 4 just before its list of four points. The documentation accuracy check of the repository read that as a count of the list and failed at `df1b858fdb` (2026-12-23 UTC). The count of the four points now stands before the list. No seat read this change.
- The round 2 list left out two edits that round made to the ledger: the wording of its Claims ledger gate and the paragraph on the 9 rows. A review of the branch at `88aa4c3078` (2026-12-23 UTC) found the gap. The list now holds a bullet for them. No seat read this change.

The record, the ledger and the metrics files are as the seats of round 3 read them.

### Noted, with no change

- The 138 gate rows of each hook run, and that the 6 rows outside the pool in those runs are the 6 skipped rows of the comparison, rest on an inference (architect P2-2, critic P2-1 and P2-2). The worker record holds no row total and no name. The comparison ran the same table at the same commit, its 138 names are distinct, and the hook sets the same variable. A ledger row of 2026-12-23 reads the 138 of the hook runs from the stage record.
- Three ledger rows show that a line exists, not where it sits (architect P2-4, critic P2-3): the offer rule, and the hook variable with no `--quick`. Each seat read the code and found the claims true.
- The Documentation accuracy gate and the paragraph on the 9 rows do not name `lefthook.yml`, which the hook row reads (architect P2-3).
- The hand-off row of the ledger names two of the things this log covers (architect P2-5).
- "That 6 is also 138 less 132" has no date on its own line (architect P2-6). The two lines above it carry 2026-12-23, and the anchoring check of the repository reports nothing on the added lines.
- No ledger row covers the sentence on the `status` field of the six W8 metrics files (architect P2-7). The ledger covers the record. Each seat checked the six files by hand.
- "98 of the 99 rows" at `86d7ce7238` is the writer's run in a second worktree (architect P2-8). No seat repeated it.
- The note of the set-2 file says that the results file "now says where the records of set 7 are" (critic P2-4). The results file names the three records that carry set 7 or its commit in their name. The proofs file and the method also hold text on set 7.
- The model and the separate context of each seat are the writer's statements (critic P2-5). The tree cannot show them.

### Dissent

The architect voted Disagree-and-Commit on one sentence of this log, which is corrected above. It raised no objection to the record.

### Strategic review

- Chesterton's Fence: N/A. The edits remove nothing from the record. They narrow one sentence and add the source of two.
- Path dependence: PASS. No Decision item changes, and the rollback line of the record stands.
- Core vs Context: N/A.
- Second-system effect: CONCERNS, unchanged from the first debate.

**Overall Strategic Assessment**: APPROVED

### Debate State

- Closed by consensus in round 3 on 2026-12-23 UTC: critic Accept, architect Disagree-and-Commit.
- Status of the record: `accepted`, unchanged.

### Recommendations

- The first recommendation of debate 4 stands: when a commit outside a merge changes a path of the method's list after `676452d9b4`, say in the record that set 8 is void and which commit did it.
- When the record is amended again, give the hook runs a tracked source for their 138 rows and for the names of the rows outside the pool, or say in the record that both are inferred from the comparison.
