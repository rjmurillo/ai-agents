# ADR Debate Log: ADR-133, the move of two amendments to an analysis file

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: [ADR-133-debate-log-6.md](ADR-133-debate-log-6.md)
- **Outcome**: Consensus in round 1: architect Accept, critic Accept. Neither seat raised a P0 or a P1. Four P2 edits to the record followed the votes, and no seat reread them.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-133-claims-ledger.md`, section "Move of 2026-12-24, the amendments of 2026-12-21 and 2026-12-23": the last 6 rows of the first table, 4 older rows that now read the analysis file, and the rerun of all 188 rows on 2026-12-24
- **ADR**: `.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The edit is prose. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that made the move also ran the debate and applied the edits. Each seat ran in a context of its own on the `sonnet` model, read the working tree, and returned its review as text.

## Scope

Debate 6 closed by consensus on 2026-12-24 UTC and the record was committed at `2bad509119` (2026-12-24). The gate set at `29d341f4f8` (2026-12-24 UTC), a merge of `origin/main` on top of that commit, then failed in the check `ADR Lifecycle Frontmatter (ratchet)`: with the amendment of 2026-12-24 the record held 586 lines against its 500-line cap. The gate asks to split the record or to move detail to an analysis or critique file and link it.

The edit that this debate reads:

- The full text of the sections "Amendment 2026-12-21, void timing sets and runs with the CPUs limited" and "Amendment 2026-12-23, timing set 8" moved to `.project-toolkit/analysis/ADR-133-amendments-2026-12-21-and-2026-12-23.md`. No sentence changed.
- The record keeps both headings, each with a short form and a pointer to the file.
- `## Status` has a new last paragraph that names the file and this log.
- The newest amendment, of 2026-12-24, stays in the record: it describes the set that stands. The two that moved describe sets that are void.

`.project-toolkit/analysis/ADR-121-amendment-2026-11-14.md` is the precedent: it holds the detail of an amendment to ADR-121 for the same cap.

The `adr-generator` skill was loaded before the edit. Its refuting seat (`analyst`, on the `haiku` model) returned 7 findings on 2026-12-24 before round 1. The ledger section says what was done for each.

## Round 1 Summary (2026-12-24 UTC)

Each seat read the working tree on top of head `29d341f4f8` (2026-12-24 UTC), with the record, the analysis file and the ledger uncommitted.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 4 |
| critic | Accept | 0 | 0 | 3 |

Each seat compared the two sections of the analysis file with the record at `2bad509119` and got an empty diff. Each found every figure of the two short forms in the full text: sets 1 to 7, the 14 `fix` commits at `28c13069fa`, 64.6 s and 108.8 s, 63.3 s against 179.5 s, `676452d9b4`, and the 138 gate rows. Each found the choice of what moved sound. The third P2 of the architect asked for no change.

### Changes after the votes

- The amendment of 2026-12-24 said "The amendment of 2026-12-23 gives the same 79.8% for set 8", and the short form does not hold that figure (architect finding 2, critic finding 1). The sentence now names the full text of the amendment.
- The first Positive line said that the amendment of 2026-12-21 "says which commits those describe", and the first Negative line said that it "lists the commits". The short form names one commit (architect finding 1, critic finding 2). Both lines now name the full text of the amendment.
- The short form gave 64.6 s and 108.8 s with no limit (architect finding 4, critic finding 3). It now says that each is one run that started above the start limit of the method. The Negative line on hosts with fewer than 8 CPUs now says that each of the two runs is one sample.
- After these edits the record holds 492 lines on 2026-12-24. The ledger row for the line count gives 492, and all 188 rows gave their recorded result on top of `29d341f4f8` (2026-12-24 UTC).

### Noted, with no change

- The record has 8 lines of room under its cap on 2026-12-24 (both seats noted the thin room). A next amendment will need the same kind of move.
- The architect did not read the Context and a part of the amendment of 2026-12-24 for more pointers into moved text, and read neither the ledger nor this log. The critic did not confirm whether this log existed. It was written after the round.

## Recommendations to the orchestrator

- A next amendment to ADR-133 should start in an analysis file, with a short form in the record.
