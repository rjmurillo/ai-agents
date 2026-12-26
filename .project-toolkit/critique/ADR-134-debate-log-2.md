# ADR Debate Log: ADR-134 amendment of 2026-12-21, void timing sets and runs with the CPUs limited

## Summary

- **Rounds**: 2 of 10
- **Prior debate log**: [ADR-134-debate-log.md](ADR-134-debate-log.md)
- **Outcome**: Consensus in round 2 (2026-12-22 UTC). The architect accepts and the critic disagrees and commits. No seat blocked in either round.
- **Final Status**: accepted, unchanged. This review sets no status.
- **Claims ledger**: `.project-toolkit/critique/ADR-134-claims-ledger.md`, the 18 rows from "Set 1 is void" to the row "No set after set 7 exists", and the section "Amendment of 2026-12-21". The seats read 17 rows; the 18th came after the confirmation (see "Confirmation of the final text"). This line said 17 until 2026-12-23.
- **ADR**: `.project-toolkit/architecture/ADR-134-pre-push-gate-worker-pool.md`
- **Panel**: architect and critic. The edit is prose and metadata. It adds no executable enforcement and changes no rule that a gate reads.
- **Limit of this review**: the session that wrote the amendment also ran the debate and applied the edits. Each seat ran in a context of its own on the `sonnet` model, read the working tree, and returned its review as text.

## Scope

A `/review` round on the change that adds the gate pool counted two findings against the accepted record.

- decision-rigor, medium: the record cites the two comparisons in which the pool gave the serial verdict, and never says that sets 1 to 7 of the paired method are void.
- devops, medium: the pool deadline of 210 s had no run below 8 CPUs.

The amendment adds one dated section before `## Consequences`, a paragraph in `## Status`, three pointers to the section, a file-size suppression comment for the taste lint after the frontmatter, and moves the frontmatter `date` to 2026-12-21. No Decision item, driver, alternative or trigger changes. `review-by: 2027-01-31` and `implemented: true` stay.

The `adr-generator` skill was loaded in Amend mode before the first write of the amendment, and its gates ran: the ledger section "Amendment of 2026-12-21" holds each result. The refuting seat found 5 faults in the first draft, and all 5 were fixed before round 1.

## Round 1 Summary (2026-12-21 UTC)

### Positions

| Seat | Vote | P0 | P1 | P2 |
|---|---|---|---|---|
| architect | Accept | 0 | 2 | 5 |
| critic | Disagree-and-Commit | 0 | 3 | 3 |

### Key Issues Addressed

- The draft called 7 void sets out of 7 "the observed rate" for the cost "More code to keep correct", and said the code changed "on every measurement so far". Both seats found this an inference: the void rule fires on any change under `scripts/validation/`, a refactor included, and all 7 sets ran while the pool was still changing. The sentence now gives the count and its limit: it gives no rate for the settled code.
- The draft did not say which rows of the Context table the void sets reach. `bd57d1fac5` is the commit that set 7 measured. A new paragraph says that the two rows describe `bd57d1fac5` and `aed1e67cad`, not the head of the branch, and that the record holds no comparison at a later commit.
- The sentence "No run exists on a host with fewer than 8 CPUs" stood in Context and in Negative with no pointer. Both lines now point to the amendment. The sentences stay, because they are true for a host.

### Major Changes Made

- The heading names its topics, as 7 of the 8 amendment headings of ADR-131 do.
- `## Status` records the acceptance date and the amendment. Its first sentence is unchanged.
- The row for set 3 names the refactor `0f61ca1104` beside the fix.
- The paragraph on the CPU-limited runs says that each is one run, gives the 1-minute load at the start of each, and says that the 3 FAIL rows of each run are advisory.

### Not applied, with the reason

- One date convention for the table (architect P2-3, critic P2-3). The table keeps the dates of its source files, and the note names the one commit whose UTC date differs.

## Round 2 Summary (2026-12-22 UTC)

### Agent Positions

| Seat | Vote | New findings |
|---|---|---|
| architect | Accept | 3 P2 |
| critic | Disagree-and-Commit | 2 P1, 3 P2 |

Each seat checked that every applied edit of round 1 is in the text and is true.

### Changes after the votes

- This log did not exist when the seats read the record that cites it (architect P2-2, critic P1-1). It lands in the same commit as the amendment.
- The Positive line that cites 27.2 s and 33.0 s had no pointer (critic P1-2). It now points to the amendment, and the amendment says what "void" means for the first Context row: its times are true for that commit and are no result of the code that ships.
- "They are all 7 sets run from 2026-12-15 to 2026-12-18" gave no source for a run window (critic P2-1, architect P2-3). It now reads "on 2026-12-21 no other set exists".
- `## Status` said the amendment "adds two facts" (critic P2-3). It now names what the amendment adds.
- The ledger section counted 13 rows where the table held 17 (architect P2-1, critic P2-2). It now gives 17, the two heads, and the rerun total at `e0c1381dbd` (2026-12-22 UTC).

Each seat confirmed these edits on the final text. See "Confirmation of the final text".

### Dissent on record

- critic, round 2: Consequences leaned on a pair of comparisons that the amendment calls void. The pointer on the Positive line and the sentence on what "void" means for the first Context row resolve this dissent. The critic said so in the confirmation below.
- critic, confirmation: the vote stays Disagree-and-Commit for one new P2, which is applied. See "Confirmation of the final text".

### Confirmation of the final text

Each seat read the final text of the record, the ledger, and this log, and returned its result on 2026-12-23 UTC.

| Seat | Vote | Result |
|---|---|---|
| architect | Accept | All five edits are in the text and true. The seat did not rerun the ledger count and did not check the figures of the Positive line again. It named one defect of this log: this section held no text. |
| critic | Disagree-and-Commit | Four of the five edits are in the text and true. One new P2: no ledger row covered "on 2026-12-21 no other set exists", which is a claim of absence. The seat also corrected the wording of its dissent in this log. |

Changes after the confirmation, all on 2026-12-23 UTC:

- The ledger has a row of kind `absence` for the claim (critic, new P2). Its search covers the tracked tree outside `.project-toolkit/critique/`. The one hit is `.project-toolkit/metrics/gate-latency-w8.md:213`, which names the file that a later set writes, and no such file is tracked.
- The ledger section now counts 18 rows and gives the rerun at `e0c1381dbd` (2026-12-22 UTC): 90 of 91 rows.
- "Dissent on record" gives the dissent in the words of the critic.
- This section has its text (architect).

No seat read the text after these four changes. They change the ledger and this log, and no line of the record.

### Strategic review

- Chesterton's Fence: N/A. The amendment removes nothing.
- Path dependence: PASS. The amendment changes no Decision item, and the rollback line of the record stands.
- Core vs Context: N/A.
- Second-system effect: CONCERNS, unchanged from the first debate. The table of void sets is the evidence for that concern, and it is now in the record.

**Overall Strategic Assessment**: APPROVED

### Debate State

- Round 2 of 10. Consensus: 1 Accept, 1 Disagree-and-Commit, 0 Block.
- Status of the record: `accepted`, unchanged.

### Recommendations

- When set 8 of the paired method stands, add its comparison of one process against workers to the record with a new amendment and a new debate log.
