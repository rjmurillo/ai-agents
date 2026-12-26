# ADR Debate Log: ADR-134, the amendment of timing sets 10 and 11

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-134-debate-log-8.md](ADR-134-debate-log-8.md)
- **Outcome**: Consensus in round 2: architect Accept, critic Accept. No P0 in either round. Round 1 gave 6 P1 findings, two of them the same, and all are applied. No edit to the record followed the votes of round 2.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-134-claims-ledger.md`, last section: 23 rows, and the rerun of all 211 rows on 2026-12-26
- **ADR**: `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The text is prose. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the amendment also ran the debate. Each seat ran in its own context on the `sonnet` model, read the working tree, and returned its review as text. Round 2 continued the context of round 1.

## Scope

Six commits of 2026-12-24 under the paths of the method that changed code made timing sets 9 and 10 void, with commits of docstrings beside them. The record gained the amendment "Amendment 2026-12-26, timing sets 10 and 11", two paragraphs of `## Status` and a short form of the amendment of set 9. The full text of that amendment moved to `.project-toolkit/analysis/ADR-134-amendment-2026-12-24-set-9.md`. The record took the number 134, because `origin/main` gave 133 to another record on 2026-12-25. The seats read the working tree on top of head `86f9f5acf1` (2026-12-26 UTC).

## Round 1 (2026-12-26 UTC)

| Seat | Vote | P0 | P1 |
|---|---|---|---|
| architect | Disagree-and-Commit | 0 | 1 |
| critic | Disagree-and-Commit | 0 | 5 |

The critic recomputed the p95 figures of set 11 from the load record and the reports and found them as the amendment gives them. The architect found the answer to trigger 1 supported by the probe of the phase 2 review.

| Finding | Seats | Change |
|---|---|---|
| Decision item 1 gave five differences and one exception, and the amendment gives another: a refresh timeout first met inside the pool can let a pooled run pass a gate that the serial run blocks | both | Item 1 names the exception and a sixth difference |
| The amendment said that a sentence of item 4 does not hold and also that no Decision item changes | critic | Item 4 names the case, and the amendment says that items 1 and 4 each gain one stated exception |
| `87560923bb` changed code and was in neither the table nor the sentence on what the table leaves out | critic | The sentence names it |
| "The two comparisons above" in the first Positive line pointed at the new comparisons | critic | It names the Context |
| Two discarded arm B runs of the workflows sample also passed 120 s, and the amendment named only the Python one | critic | All three are given |

Three notes were applied too: the reason that arm A has no p95 over the kept pairs, labels on the set 10 figures, and trigger 1 in `## Status`.

## Round 2 (2026-12-26 UTC)

| Seat | Vote | P0 | P1 |
|---|---|---|---|
| architect | Accept | 0 | 0 |
| critic | Accept | 0 | 0 |

### Notes of the seats, with no change

- The record holds 498 lines on 2026-12-26 against its 500-line cap. A next amendment moves text out first (both seats).
- Trigger 1, as worded, can fire again on the difference that the amendment accepts (architect).
- The Negative list leaves out the race in the owner check. The Limits of the amendment give it (critic).
- The count of more than 1,700 repeats rests on the text of the results file (critic).
- Neither seat traced the three Limits through `pre_pr_pool_stop.py` and `pre_pr_pooled_gate.py`, and neither ran a test.

## After the votes, 2026-12-26

Commit `b0f9968a97` (2026-12-26) added a paragraph to the preface of `.project-toolkit/analysis/ADR-134-amendment-2026-12-24-set-9.md`. It names two more limits of the directory rename. No seat of this debate read it. The record itself did not change after the votes.
