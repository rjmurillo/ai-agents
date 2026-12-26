# ADR Debate Log: ADR-134, the edits that followed the votes of debates 6 and 7

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-134-debate-log-7.md](ADR-134-debate-log-7.md)
- **Outcome**: Consensus in round 1: architect Accept, critic Accept. Neither seat raised a P0 or a P1. No edit to the record, the analysis file or a row of the ledger followed the votes. One cell of the ledger, which was left open for the outcome, was filled.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-134-claims-ledger.md`, section "Review of 2026-12-24 of the edits that followed the votes of debates 6 and 7": 1 row, and the rerun of all 189 rows on 2026-12-24
- **ADR**: `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The text is prose. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the edits also ran the debate. Each seat ran in a new context on the `sonnet` model, read the working tree, and returned its review as text. The brief told the seats to report a P0 or P1 only for a false statement, a broken pointer or a contradiction, and to put anything smaller under notes, so that no edit would follow the votes.

## Scope

Debate 6 closed by consensus in its round 2 on 2026-12-24 UTC. Three edits to the record and two to the ledger followed those votes. Debate 7 closed by consensus in its round 1 on 2026-12-24 UTC. Four edits to the record followed those votes. No seat reread any of them. The protocol says that any later edit to the record starts a new debate in a new log. A review of this branch counted the same gap against debate 4, and debate 5 closed it. This debate closes it for debates 6 and 7.

The seats read these items in the final text:

1. The amendment of 2026-12-24 says that the comment in `GatePool.close` names the manager thread of a broken executor, and that the wait in the branch for a shutdown thread that did not start needs a broken executor.
2. The Negative bullet on the stop path with no deadline reads "the lock of a broken executor".
3. "132 of the 138 gates offered to the pool" in the paragraph on set 9.
4. The ledger row on the comment, and the hand-off row of the ledger section for the amendment of 2026-12-24.
5. "The full text of the amendment of 2026-12-23 gives the same 79.8% for set 8".
6. The first Positive line and the first Negative line name the full text of the amendment of 2026-12-21.
7. The short form of the amendment of 2026-12-21 says that each CPU-limited run is one run that started above the start limit of the method.
8. The Negative line on hosts with fewer than 8 CPUs ends "each one sample".
9. The sentence of `## Status` that names this log. It is the one edit to the record made for this debate, and the seats read it. The record holds 494 lines on 2026-12-24.
10. The ledger section for this debate.

The seats also read logs 6 and 7 whole.

## Round 1 Summary (2026-12-24 UTC)

Each seat read the working tree on top of head `b74a4a7486` (2026-12-24 UTC), with the record and the ledger uncommitted.

### Positions

| Seat | Vote | P0 | P1 |
|---|---|---|---|
| architect | Accept | 0 | 0 |
| critic | Accept | 0 | 0 |

Each seat found all 10 items true and applied. Each read `GatePool.close` in `scripts/validation/pre_pr_pool.py` for item 1 and found that only `_drain` asks the executor to shut down, and that `_drain` does not run in that branch. Each found the 79.8% of item 5 and the loads of item 7 in the analysis file. Neither seat found a sentence of log 6 or log 7 that is false for the tree it read. The counts in those logs (182 rows, 188 rows, 492 lines) are those of their time.

### Notes of the seats, with no change

- The record says that the comment names "the manager thread of a broken executor". The comment says "broken, or was asked to shut down". The sentence is narrower than the comment and true for this branch. The ledger row holds the comment's own words (both seats).
- The architect ran no ledger row and did not read the Context and Decision sections whole. The critic read one of the 36 runs of the worker record for item 3 and did not recheck the load numbers or the 43-row count of log 6.
- The critic noted that no test covers the branch for a shutdown thread that did not start, and did not search the tests. The note is wrong: `test_drain_thread_failure_stops_workers_and_preserves_refusal_fallback` in `tests/validation/test_pre_pr_pool_startup.py` covers the branch. Log 6 says only that its change added no test of it. Corrected on 2026-12-26 after a `/review` finding.
- The record has 6 lines of room under its cap on 2026-12-24.

## Recommendations to the orchestrator

- A next amendment to ADR-134 starts in an analysis file.
