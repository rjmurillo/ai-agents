# ADR Debate Log: ADR-072, one dated fact in decision 4

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-072-jtbd-plugin-architecture-debate-log.md`
- **Outcome**: Consensus
- **Final Status**: accepted (unchanged; this debate reviewed an edit of one sentence of an accepted record)

Subject: line 373 and the frontmatter `date` (line 7) of `.project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md`. The edit came after the close of the prior debate log, so it has its own log, as `src/claude/skills/adr-review/references/debate-protocol.md` (section "Round Cap") requires.

- Line 373 before (2026-12-15): "anywhere: `grep -n '072' .project-toolkit/architecture/ADR-064-commands-to-skills-migration.md`".
- Line 373 after (2026-12-15): "at `2638cc2d8e` (2026-12-15), a commit without the ADR-064 amendment of 2026-12-15 that names ADR-072: `git show 2638cc2d8e:.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md | grep -n '072'`".
- Line 7 before: `date: 2026-06-09`. Line 7 after: `date: 2026-12-15`.

Lines 372 and 374 did not change. The record has 628 lines on 2026-12-15, as before the edit.

Why the edit: the passage said that ADR-064 "does not mention ADR-072 anywhere" and cited a `grep` of the working tree that "exits 1". PR 8151 adds the ADR-064 amendment of 2026-12-15, which names ADR-072 on 2 lines (363 and 482, working tree of 2026-12-15). That made the statement false in the tree of the same PR. Round 4 of the fresh `/review` invocation of the branch (architect axis, 2026-12-15) counted it as one low finding. The edit binds the statement to the commit where it is true. The brief for the edit limited it to that statement.

Claims ledger: `.project-toolkit/critique/ADR-072-claims-ledger.md`. Rows 1 to 3 support line 373, and row 6 supports line 7. Each seat received its path.

## Panel

Reduced panel: architect and critic. `AGENTS.md` says "full panel for executable enforcement or rules gates read, else architect+critic". The second case applies. Line 373 sits under `## Decision`, in `### 4. Milestoned, with M5 as the contract-breaking step`, but it is part of a note about a citation that an earlier revision retracted. The edit changes no decision item, no milestone, no condition, no test, no gate, and no rule that a gate reads. Each seat answered that question with "no" in Phase 1.

## Phase 0: related work

- PR 8151 holds this edit and the ADR-064 amendment of 2026-12-15 that caused it.
- The prior debate log quotes the retracted sentence on its lines 182 and 183 (2 lines on 2026-12-15). That is input to the residual note below.

## Round 1 Summary

### Key Issues Addressed

Phase 1. Each seat ran the command that line 373 cites. Each seat found:

- `git show 2638cc2d8e:.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md | grep -n '072'` prints no line, and `grep` exits 1 (run of 2026-12-15).
- `2638cc2d8e` is a commit of 2026-12-15.
- ADR-064 in the working tree names ADR-072 on 2 lines on 2026-12-15: line 363, under the amendment heading at line 322, and line 482.
- The diff of the record holds 2 changed lines on 2026-12-15: line 7 and line 373.
- The frontmatter `date` is the "last updated" field (`.project-toolkit/architecture/ADR-073-adr-lifecycle-frontmatter.md:49`), so `2026-12-15` is correct for this edit.
- The point of the passage ("The point stands on the shipped change alone") rests on lines 360 to 367, which did not change.

No seat found a P0 or a P1.

P2 findings of Phase 1:

- architect and critic: line 373 is one long line, and the lines beside it wrap near 80 characters.
- architect: the exit code of the pipeline is the exit code of `grep`, so a `git show` that fails gives the same code. The empty output at the commit and the 2 hits in the working tree (2026-12-15) rule that out here.
- critic: "does not mention ADR-072 at `2638cc2d8e`" reads less smoothly than a past tense form with "anywhere".
- architect and critic, on text that the edit did not change: lines 371 to 372 say that a search for the retracted sentence "returns only this record", and the prior debate log holds that sentence also. The prose section `## Date` (lines 115 to 117) holds `2026-06-09`, which is the date of the decision and not the last update.

### Major Changes Made

Phase 3. No change to the text after Phase 1.

- Not applied: a wrap of line 373. The record has 628 lines on 2026-12-15, which is past the 500-line cap of the lifecycle gate, and `scripts/validation/adr_lifecycle_baseline.json` holds it at its baseline, so the record cannot grow by a line.
- Not applied: a note on the pipeline exit code. The statement is correct, and the ledger records the output.
- Not applied: the past tense form. It changes line 372, and the brief limited the edit to the statement on line 373.
- Not applied: a change to lines 371 to 372 or to `## Date`. Both are outside the brief. The ledger holds each as a residual note.

Before Phase 1, the documentation accuracy gate gave one wording note on an earlier form of line 373 ("before its amendment of 2026-12-15 named ADR-072"): the two commits carry the same date, so "before" gave no order. The final form states a fact about the tree of the commit. The seats reviewed the final form only.

### Agent Positions

Phase 4, convergence check. The text did not change after Phase 1, so the position that each seat gave with its Phase 1 answer is its vote on the final text.

| Agent | Position | Notes |
|-------|----------|-------|
| architect | ACCEPT | No reservation; 3 P2 items on record |
| critic | ACCEPT | No reservation; 4 P2 items on record |

### Next Steps

None for the record. Status stays `accepted`. The ADR index (`.project-toolkit/architecture/README.md`) changes on one row: the date of ADR-072 reads `2026-12-15`.

## Residual P2 Findings

Flagged to the owner, not filed as issues:

- Line 373 is long (architect, critic), the pipeline exit code is the exit code of `grep` (architect), and the tense on line 372 (critic), as above.
- On text outside the edit: the clause on lines 371 to 372 is not exact, because 2 tracked files hold the retracted sentence on 2026-12-15 (the record and the prior debate log); and the prose `## Date` differs from the frontmatter `date`.

## Strategic review

| Lens | Assessment | Note |
|---|---|---|
| Chesterton's Fence | N/A | The edit removes no statement of a decision |
| Path dependence | PASS | The edit changes no decision item and no shipped file |
| Core against context | N/A | The edit builds nothing |
| Second-system effect | PASS | The edit corrects one dated fact and adds no claim |

**Overall Strategic Assessment**: APPROVED
