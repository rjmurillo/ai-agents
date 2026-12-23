# ADR Debate Log: ADR-133 correction of 2026-12-23 to the amendment of 2026-12-21

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-133-debate-log-2.md](ADR-133-debate-log-2.md)
- **Outcome**: Consensus. Both seats voted Accept in round 2. Round 1 gave Accept and Disagree-and-Commit.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-133-claims-ledger.md`, the 8 rows from "At `28c13069fa`, 14 commits of type `fix`" to the end of the first table, and the section "Correction of 2026-12-23"
- **ADR**: `.project-toolkit/architecture/ADR-133-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The edit is prose and metadata. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the correction also ran the debate and applied the edits. Each seat ran in a context of its own on the `sonnet` model, read the working tree, and returned its review as text.

## Scope

Debate 2 closed by consensus on 2026-12-22. Round 3 of the `/review` of the change that adds the gate pool then counted three findings in text that debate 2 had accepted (2026-12-23 UTC).

- decision-rigor, medium: "It gives no rate for the settled code" presumes that the pool code settled. Fix commits kept landing under `scripts/validation/` after the commit that made set 7 void, and the Negative line "More code to keep correct" had no pointer to that history.
- decision-rigor, low: "They bound the cost of fewer workers" rests on one run for each CPU count.
- decision-rigor, analyst, architect, roadmap, spec-compliance and correctness, low: the Summary of debate log 2 said 17 ledger rows, and the ledger holds 18.

The correction changes the frontmatter `date`, one paragraph of `## Status`, two passages of the amendment, and the first Negative line. It changes no Decision item, no Context row and no status. Line 9 of debate log 2 now says 18 rows and says that the seats read 17.

The `adr-generator` skill was loaded in Amend mode before the first write of the correction, and its gates ran: the ledger section "Correction of 2026-12-23" holds each result.

## Round 1 Summary (2026-12-23 UTC)

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 7 |
| critic | Disagree-and-Commit | 0 | 1 | 3 |

Each seat ran the commands of the ledger rows that it doubted. Both found the corrected sentences true and found no contradiction with Context, Decision, Consequences, Reversibility or the re-evaluation triggers.

### Changes after the votes

- Three commits were cited with no ISO date (critic P1, architect F6). The sentence now dates `35c6cb33ce`, `744d98be12`, `84762e298d` and `28c13069fa`, and the ledger has a row for the three dates.
- "No timing set exists after set 7" had no scope (architect F2). It now reads "The tracked tree holds no timing set after set 7".
- The Negative pointer said that the amendment lists "the fixes" that followed each timing set (architect F3, critic P2). The table also holds a refactor and two ratchet counts, so the pointer now says "the commits".
- `## Status` said "Three sentences of the amendment were corrected" (architect F4, critic P2). It now says two passages of the amendment and the first Negative line.
- "They do not show" had no clear subject, and "no bound on it" was vague (architect F5). The text now reads "One sample sets no upper limit on that cost. The two runs do not show".
- Line 9 of debate log 2 ended with a stray quote mark (architect F7). It is removed.
- This log did not exist when the seats read the record that cites it (architect F1, critic P2). It lands in the same commit as the correction.

### Not applied

Nothing. Every finding of round 1 is applied.

## Round 2 Summary (2026-12-23 UTC)

Each seat reread the final text in the working tree on top of head `d9d5863504` (2026-12-23 UTC), with the correction uncommitted. The architect reread the listed passages of the record and the ledger rows of the correction, not the whole of either file. The critic reread the four files. Outcome, this summary and the Debate State of this log held placeholders when the seats read it.

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 0 | 2 |
| critic | Accept | 0 | 0 | 0 |

The architect found its 7 findings of round 1 applied. The critic found its 4 findings applied and withdrew its dissent, because its P1 is applied. Each seat ran ledger commands again: the count of 14 `fix` commits, the three commit messages, the search for a timing set after set 7, and the commit dates gave the recorded results.

### Changes after the votes

- The record dates `35c6cb33ce` and no ledger row held that date (architect P2). The ledger now has the row "`35c6cb33ce` is dated 2026-12-18 in UTC". The correction has 8 rows, and the ledger holds 99.
- The Scope of this log names six axes for the finding on 17 rows, and the brief that the seats read said three (architect P2). The six are right: the round 3 output of each of the six holds the finding at line 9 of debate log 2. The brief was wrong and is a scratch file. This log needed no change.

The seats did not reread the new ledger row, the changed counts in the ledger section, or this summary.

### Dissent

None stands. The critic's dissent of round 1 was the missing dates, now applied.

### Strategic review

- Chesterton's Fence: N/A. The correction removes one claim that the evidence did not carry.
- Path dependence: PASS. The correction changes no Decision item, and the rollback line of the record stands.
- Core vs Context: N/A.
- Second-system effect: CONCERNS, unchanged from the first debate. The corrected text now says that the record does not show the code as settled.

**Overall Strategic Assessment**: APPROVED

### Debate State

- Closed by consensus in round 2 on 2026-12-23 UTC: architect Accept, critic Accept.
- Status of the record: `accepted`, unchanged.

### Recommendations

- When a timing set of the paired method stands, add to the record whether a `fix` commit under `scripts/validation/` followed it. That is the first evidence the record can cite for settled code.
