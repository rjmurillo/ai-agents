# ADR Debate Log: ADR-134, the amendment of 2026-12-24 for timing set 9

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-134-debate-log-5.md](ADR-134-debate-log-5.md)
- **Outcome**: Consensus in round 2: architect Accept, critic Accept. Round 2 raised no P0 and no P1. Three small edits to the record and two to the ledger followed the votes of round 2, and no seat reread them.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-134-claims-ledger.md`, section "Amendment of 2026-12-24, timing set 9": the 43 rows of the amendment and the rerun of all 182 rows on 2026-12-24
- **ADR**: `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The text is prose and metadata. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the amendment also ran the debate and applied the edits. Each seat ran in a context of its own on the `sonnet` model, read the working tree, and returned its review as text. Round 2 used two new contexts. Their brief listed each finding of round 1 and what was done for it. The briefs allowed no long job. The writer reran the ledger after each round.

## Scope

Debate 5 closed by consensus on 2026-12-23 UTC on the amendment for timing set 8. Four fixes to the pool then landed under the paths of the method's void rule, so set 8 is void. The paired method ran again as set 9 on 2026-12-23 and 2026-12-24 UTC, with arm B at `377dad4f3f` (2026-12-23) and arm A at `f4bba9ee56` (2026-12-23).

This debate reads the edit to the record that follows from that:

- a new last paragraph of `## Status` that names this log;
- two sentences under the amendment of 2026-12-23 that mark set 8 as void;
- the new section "Amendment 2026-12-24, timing set 9": the four fixes that made set 8 void, the numbers of set 9, the limit of their scope, the fourth comparison of one process against 8 workers, the cost of `fdae262211`, the triggers, and one stop path that is still open;
- three changes to the Negative list of Consequences.

The `adr-generator` skill was loaded before the first edit. The refuting seat of its exit gates (`analyst`, on the `haiku` model) returned 4 findings on 2026-12-24, and all 4 were applied before round 1. The ledger section names them.

## Round 1 Summary (2026-12-24 UTC)

Each seat read the working tree on top of head `cdc4bdacdb` (2026-12-24 UTC), with the record and the ledger uncommitted.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept, on conditions | 0 | 3 | 4 |
| critic | Accept, on conditions | 0 | 3 | 3 |

### Changes after the votes

- The amendment of 2026-12-23 carried no mark that set 8 is void (architect P1). Two sentences under its heading now say so and point to the amendment of 2026-12-24.
- The first line of the Negative list pointed at a count of fixes that the four later fixes are not part of (architect P1, critic P2). The line now says that the four fixes that followed set 8 are not among that count, and one ledger row checks that none of the four is an ancestor of `28c13069fa`.
- The open stop path stood only in the amendment (architect P1), and the text gave it no consequence (critic P1). The amendment now says that the stop call of that branch has no deadline of its own and cites the comment in `GatePool.close`. The Negative list holds a new bullet for it. The text claims no measured hang.
- The 67.5 s had no limit of scope (critic P1). The amendment now says that both arms leave out `push-ref-policy`, that the Python fixture starts 21 of the 25 named jobs of the hook, and that set 9 does not give the time of a push with all applicable jobs.
- The rename of the pool directory can be refused (critic P1). The table row of `87082c2063` now says that the tree is then removed in place as before, and that the earlier gap stays for that case.
- The cost of `fdae262211` was not in Consequences (architect P2, critic P2). The Negative bullet on per-gate times now gives it: one gate went from a median of 2.88 s to 13.55 s.
- The effect of the five moves of the local `origin/main` was not stated (architect P2, critic P2). The paragraph on set 9 now names the one file that the five commits change under the paths of the method's list, says that neither arm holds that change, and says that the gates gave the same state and reason in every run of each arm and class.
- The order of the two runs of the fourth comparison could explain a part of the difference in load (critic P2). The amendment now gives the two load medians and says that the method cannot separate the effect of the order.
- Triggers 5 and 6 were not named as untested (architect P2). One sentence now says so.
- The ledger gained 9 rows for the new sentences, 43 for the amendment in all. On 2026-12-24, on top of `cdc4bdacdb` (2026-12-24 UTC), all 182 rows gave their recorded result.

### Not applied

- One unscored run of set 9 counted 3 advisory findings where the other 71 runs counted 4, after one issue lookup returned no usable state (a note of the critic on trigger 1). The results file holds that run. The state and reason of that gate did not differ, and trigger 1 reads a pooled run against a serial run of the same tree, which is the fourth comparison.

### Open after the round

- This log did not exist (architect P2). It was written after round 2 and goes into the same commit as the record.

## Round 2 Summary (2026-12-24 UTC)

Two new seats read the working tree on top of head `cdc4bdacdb` (2026-12-24 UTC), with the record and the ledger uncommitted.

### Positions

| Seat | Vote | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|
| architect | Accept | 0 | 0 | 3 | 0 |
| critic | Accept | 0 | 0 | 1 | 1 |

Each seat found every finding of its seat from round 1 applied, apart from this log. The architect ran `git merge-base --is-ancestor` for the four fixes against `28c13069fa` and found none an ancestor, and found all four in `377dad4f3f`. The critic read `scripts/validation/pre_pr_pool.py`, the results file and the proofs file. The critic said that it read only the ledger rows on the ancestor claims and the dates of set 9, and that it did not recheck the load numbers.

### Changes after the votes

- The cited comment covers less than the sentence said (critic N1, and the check that the architect asked for in its second finding). The comment stands in the branch for an abort or a spent deadline. It names an executor "that is broken, or was asked to shut down". In the branch for a shutdown thread that did not start, nothing asked the executor to shut down. The amendment now says that the comment names the manager thread of a broken executor, and that the wait in this branch needs a broken executor. The Negative bullet now reads "the lock of a broken executor". The ledger row for the comment now gives the comment's own words and checks one more line of it.
- "132 gates offered" stood a few lines from "the 138 gates" with no word on the difference (architect finding 3, critic N2). The sentence now reads "132 of the 138 gates offered to the pool". The amendment of 2026-12-23 holds the reason for the 6.
- The hand-off row of the ledger section now gives the outcome of this debate.
- After these changes the ledger held 182 rows on 2026-12-24, and all 182 gave their recorded result on top of `cdc4bdacdb` (2026-12-24 UTC).

### Noted, with no change

- "Set 8 is the eighth void set" agrees with the sentence that sets 1 to 7 are void (architect finding 1). The seat asked for no change.
- The branch for a shutdown thread that did not start is described from the code. No run of this workstream entered it, and no test of the branch was added in this change.

## Recommendations to the orchestrator

- The stop path with no deadline is a known open item of the pool. It needs a deadline on the stop call or a removal of the directory in that branch that no gate can still read. That is a change under `scripts/validation/`, so it voids a timing set.
- Set 9 gives the time of the fixture, not of a push with all applicable jobs. A later set that includes `push-ref-policy` would close that limit.
