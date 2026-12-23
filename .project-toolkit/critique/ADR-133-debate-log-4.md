# ADR Debate Log: ADR-133 amendment of 2026-12-23, timing set 8

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-133-debate-log-3.md](ADR-133-debate-log-3.md)
- **Outcome**: Consensus. Both seats voted Accept in round 2. Round 1 gave two Accept votes on the condition that the P1 findings were applied.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-133-claims-ledger.md`, the 31 rows from "Arm B of set 8 is `676452d9b4`" to the end of the first table, and the section "Amendment of 2026-12-23, timing set 8"
- **ADR**: `.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The edit is prose and metadata. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the amendment also ran the debate and applied the edits. Each seat ran in a context of its own on the `sonnet` model, read the working tree, and returned its review as text. Round 2 used two new contexts, each with a brief that listed the round 1 findings of both seats.

## Scope

Debate 3 closed by consensus on 2026-12-23 UTC. Its one recommendation asked the record to say, once a timing set of the paired method stands, whether a `fix` commit under `scripts/validation/` followed it. Timing set 8 ran on 2026-12-23 UTC and its records are in the tracked tree, so the record gains the section "Amendment 2026-12-23, timing set 8" and one paragraph of `## Status`.

The amendment adds four things: the result of set 8, the state of the 14 `fix` commits against the commit that set 8 measured, a third comparison of one process against workers, and the share of the job in the stage record of set 8. It changes no Decision item, no Context row and no status. The frontmatter `date` was 2026-12-23 already.

The `adr-generator` skill was loaded in Amend mode before the first write of the amendment, and its gates ran: the ledger section "Amendment of 2026-12-23, timing set 8" holds each result.

## Round 1 Summary (2026-12-23 UTC)

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept, on condition | 0 | 2 | 7 |
| critic | Accept, on condition | 0 | 3 | 3 |

Each seat ran all 22 ledger rows that existed then, and each row returned its recorded result. Both found every figure and date of the amendment in the files. The findings are about how the amendment fits the rest of the record and about sentences that said less than they should.

### Changes after the votes

- The Context, the first Positive line and the Rationale row for the serial runner count two comparisons (architect P1-1, critic P1-1). The amendment now says that the count of two is that of 2026-12-20, that there are three on 2026-12-23, and that the third is the only one at the commit that set 8 measured.
- "A later change under `scripts/validation/` makes set 8 void" named one path of five and left out the merge exception (architect P1-2, critic P1-3). The sentence now names the five paths of the method's list and the exception for a merge of `origin/main`.
- "No commit outside a merge follows `676452d9b4`" was true by construction at that head (architect P2-1, critic P1-3). The amendment now says that its own commit changes no path of the list and that the results file holds the command for any later head. The ledger row says that the range is empty at `676452d9b4`.
- The share paragraph ended on a bare number (critic P1-2). It now says that the Context sentence holds for set 7 and for two of the three samples of set 8, and that the job is the largest stage of arm A in all three.
- 132 and 138 stood eight lines apart with no link (architect P2-2, critic P2-1). The amendment now says that the pool was offered 132 of the 138 gate rows, and that 33 of the 36 arm B runs are scored.
- Arm A was called the serial arm only in the last paragraph (architect P2-3). It is now named at first use.
- The amendment did not say that no re-evaluation trigger is met (architect P2-4). Its first paragraph now says so.
- The shares were whole percents with one figure to a decimal place (architect P2-5). The text now says "as whole percents".
- The third comparison did not say which run had the higher load (critic P2-2). It now does.
- The goal was read against one sample (critic P2-3). The amendment now gives the longest arm B run of any sample, 90.3 s, and says that the method gives a p95 for the warm Python sample alone.
- The ledger section named one older row whose command now returns a new result (architect P2-6). It now names two.
- The ledger gained 9 rows for the sentences that these changes added. It holds 130 rows on 2026-12-23.

### Not applied

- A `git diff` form of the void command (architect P2-1). The command is the method's own text, and the method says that a merge of `origin/main` does not void a set.
- "No Decision driver rests on the 80% line" (critic P1-2, second half). No ledger row checked it when the edit was made. The critic read Decision Drivers in round 2 and found no use of the figure there.

## Round 2 Summary (2026-12-23 UTC)

Each seat read the final text in the working tree on top of head `676452d9b4` (2026-12-23 UTC), with the amendment uncommitted.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 2 |
| critic | Accept | 0 | 0 | 2 |

The architect found its 2 P1 findings and 5 of its 7 P2 findings applied, one applied in part, and one waiting on this log. The critic found its 6 findings applied. The critic ran all 31 ledger rows and each returned its recorded result. The architect ran 9 rows and read 3 passages directly.

### Changes after the votes

- The amendment did not say what the 6 rows outside the pool are (architect N1, critic P2-B). It now says that the worker record does not name them. That record holds three fields for each run: `workers`, `gates_offered` and `gates_run_in_caller`.
- The ledger tied 2 of the 6 triggers to a fact (architect N2). The self-consistency row now names a fact for each of the six.
- One ledger row proved that the job is the first row of each stage table, and its claim said "largest" (critic P2-A). The claim now says what the command shows.

The seats did not reread these three changes or this log.

### Dissent

None.

### Strategic review

- Chesterton's Fence: N/A. The amendment removes nothing. It dates two statements of the amendment of 2026-12-21 that set 8 overtook.
- Path dependence: PASS. The amendment changes no Decision item, and the rollback line of the record stands.
- Core vs Context: N/A.
- Second-system effect: CONCERNS, unchanged from the first debate. The amendment says that one standing set does not show that the code is settled.

**Overall Strategic Assessment**: APPROVED

### Debate State

- Closed by consensus in round 2 on 2026-12-23 UTC: architect Accept, critic Accept.
- Status of the record: `accepted`, unchanged.

### Recommendations

- When a commit outside a merge changes a path of the method's list after `676452d9b4`, say in the record that set 8 is void and which commit did it.
- Name the 6 gate rows that the pool is not offered, from the code that fills `offered`, the next time the record is amended.
