# ADR Debate Log: ADR-134, the limit grows with the host load

## Summary

- **Rounds**: 5 of 10
- **Prior debate log**: [ADR-134-debate-log-9.md](ADR-134-debate-log-9.md)
- **Outcome**: Consensus in round 2, and again in rounds 4 and 5 after the text changed: architect Accept, critic Accept. No P0. One P1, in round 3, applied. Round 1 gave 8 P2 findings: 7 applied, 1 declined. Round 3 gave 5 P2 findings: all applied.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-134-claims-ledger.md`, section "Amendment of 2027-01-01, the limit grows with the host load"
- **ADR**: `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The text is prose. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the amendment also ran the debate. Each seat ran in its own context on the `sonnet` model, read the working tree, and returned its review as text. Rounds 2 to 5 continued the context of round 1.

## Scope

PR #8707 (`7e9a567a1f`, 2027-01-01) made the time limit of the worker pool grow with the host load. The record still gave a flat 210 s. The amendment changes Decision item 4 and one Negative line, adds the section "Amendment 2027-01-01, the limit grows with the host load", and turns the list of changes in `## Status` into a table to stay inside the 500-line cap. The inventory row of `base_fetch_lock.py` and `prompts/long-job.md` change in the same way, and the seats read them too. The code does not change. In rounds 1 and 2 the seats read the working tree on top of head `7e9a567a1f` (2027-01-01), in rounds 3 and 4 on top of `2a5708b49` (2027-01-01), and in round 5 on top of `82531074d` (2027-01-01).

## Round 1 (2027-01-01)

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 4 |
| critic | Accept | 0 | 0 | 4 |

| Finding | Seat | Change |
|---|---|---|
| The limit can pass the 240 s that the hook declares, and the text did not say so | architect | Item 4 says that it exceeds the declared 240 s |
| A hung gate can pass the 300 s target of ADR-104 | architect | The first cost names the target |
| The evidence for the growth was not given | architect | The amendment says that PR #8707 tested it with a base of 90 s |
| Re-evaluation trigger 3 could also count failures at 420 s | architect | Declined. A wider trigger is a new policy, and this change only records the limit as merged. The critic found that trigger 3 stays valid as written |
| Only the hook on a host grows the limit | critic | Item 4 says so |
| The limit grows only while a gate has no result | critic | Item 4 and the inventory row say so |
| The 60 s left for a late rerun needs both a full slot wait and growth to 420 s | critic | The third cost gives both conditions |
| `prompts/long-job.md` did not give the condition for the growth | critic | The prompt gives it |

## Round 2 (2027-01-01)

| Seat | Vote | P0 | P1 |
|---|---|---|---|
| architect | Accept | 0 | 0 |
| critic | Accept | 0 | 0 |

Both seats read the final text and agreed with the declined finding. The critic checked the 240 s, 300 s and 90 s figures against their sources.

## Round 3 (2027-01-01)

The decision-rigor axis of the repository review returned WARN on commit `2a5708b49` (2027-01-01), after round 2. The amendment left out facts that the description of PR #8707 gives. The text changed before this round:

| Finding of the review | Change |
|---|---|
| The load of the run itself counts, and earlier load barely does | New row "Load" |
| The record named no other design | New row "Other designs" |
| The evidence for the reason is thin, and the text did not say so | New rows "Reason" and "Test" |
| No trigger names a failure at the grown limit | New row "Open gap". The triggers do not change, as in round 1 |
| "In a container" is true only for a container that the code can detect | Item 4, the inventory row and `prompts/long-job.md` say "detected" |
| Four older ledger rows read as current | Each row says that the last section supersedes it |

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 2 |
| critic | Disagree-and-Commit | 0 | 1 | 3 |

| Finding | Seat | Change |
|---|---|---|
| P1: "It names no other" was false. The PR also gives no override setting and no growth during startup | both (P2 for the architect) | The row names all four |
| A hung gate takes 420 s only on a busy host | architect | The Costs row says so |
| "The one saved log" and "No one replayed" claimed more than the PR says | critic | "One saved log", "The PR author did not replay them" |
| A load average falls slowly, so load that just fell still counts in part | critic | "Load that fell well before that moment barely counts" |
| Trigger 3 already covers a start load under 16.0 | critic | The gap names a start load of 16.0 or more |

## Round 4 (2027-01-01)

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 0 |
| critic | Accept | 0 | 0 | 0 |

## Round 5 (2027-01-01)

Round 2 of the repository review passed on `82531074d` (2027-01-01) with four low findings. Two were in this log and are corrected. Two changed the amendment: the Reason row now names PR #8703, and the Test row adds the run on the real 210 s base.

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 0 |
| critic | Accept | 0 | 0 | 0 |

### Notes, with no change

- The record holds 500 lines on 2027-01-01, which is its cap. A next amendment moves text out first.
- No test ties this prose to the constants in the code. A later change of the limit can make the record stale again.
- No seat ran a test, and no one replayed the pushes that failed at 210 s.
