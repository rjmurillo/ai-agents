# ADR-064 debate log 7 for the W2 call count, the direct file reads, and the scope of the default install test

Claims ledger [ADR-064-claims-ledger-7.md](ADR-064-claims-ledger-7.md). Both reviewers received the ledger path before the review.

## Summary

- **Rounds**: 2 of 10, on 2026-12-18.
- **Prior debate log**: [ADR-064-debate-log-6.md](ADR-064-debate-log-6.md), closed by consensus.
- **Outcome**: Consensus
- **Final Status**: accepted (unchanged; this debate reviewed a correction to an accepted record)

Subject: the second correction of 2026-12-18 to the section `## Amendment 2026-12-15` of `.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md`, plus the line under `## Date`. The correction changes 7 lines in place on 2026-12-18, and the record stays at 499 lines.

Panel: the reduced panel of architect and critic. The correction changes evidence prose and the Reversibility text, which describes what `tests/test_default_install_packaging.py` catches. It changes no term of decision items 1 to 4 and no rule that a gate reads. The test file changes in the same pull request, and the `/review` of that pull request covers it. Each seat ran as a subagent with the `opus` model setting, read the tree, and edited nothing.

## Phase 0 related work

- PR #8151 holds this change. A `/review` round on `e5781ffa33` (2026-12-18) returned 4 findings on this record, and this correction answers them.
- PR #8146 (W2) was open and not merged on 2026-12-18, at head `ba2e25bb6e` (2026-12-15). Its branch holds W2 run 1 and run 2.
- Debate log 6 reviewed the first correction of 2026-12-18. That log is closed and stays as written.

## Exit gates of the writer, before round 1

- Gate 1, claims ledger: VERIFIED. 11 rows on 2026-12-18.
- Gate 2, documentation accuracy: VERIFIED after 2 corrections on 2026-12-18. One agent on `sonnet` read each changed sentence of this record and of ADR-072 against the test file, the W2 files at `ba2e25bb6e` (2026-12-15), and git. It found no inaccurate sentence and no contradiction. It reported 2 gaps of precision, and the writer applied both. One was in Reversibility: the text counted "three such changes", and the test fails in more ways than 3. Wall time 74 seconds, 93,546 subagent tokens, for the two records together.
- Gate 3, self-consistency: VERIFIED. Decision 3, the Consequences bullets, and Reversibility give the same W2 counts and the same scope of the test.
- Gate 4, refuting seat: no row refuted on 2026-12-18. One `analyst` agent on `haiku`, with read and search tools only, did not refute 6 rows and marked 5 rows UNAVAILABLE because each needs git or a test run. Wall time 51 seconds, 56,335 subagent tokens.
- Gate 5, hand-off: VERIFIED. Gate escapes: 0.
- Model cost of the gates and seats in money, and writer correction time, are unavailable.

## Round 1 Summary

### Key Issues Addressed

Each seat read the 7 changed lines against the test file and the W2 files on 2026-12-18. Both voted ACCEPT. No P0 and no P1. The seats raised 3 P2 items on line 455:

- The line did not name the frontmatter key that the test looks for.
- The line said "the manifest" and did not give its path. The test reads one manifest path for each tree.
- The line read as a full list of what the test catches for the install entry. The test checks 3 things there.

### Major Changes Made

The writer applied the 3 items on 2026-12-18, so the text changed after the votes and round 2 followed. Line 455 names `disable-model-invocation`, gives the path `<tree>/.claude-plugin/plugin.json`, and says "in one of these ways" before the 3 checks. Ledger rows 5 and 7 use the same words.

## Round 2 Summary

### Key Issues Addressed

Each seat read line 455 against the test file and ran the test file on 2026-12-18: 22 passed. Both confirmed 499 lines. No P0 and no P1. The architect found no issue. The critic found 1 P2: ledger row 7 says that the test reads no other manifest path, and its command did not show that. The row now holds the search that shows it.

### Major Changes Made

None. The ADR text did not change after the round 2 votes.

## Agent Positions

One column for each round. Each cell is the position of the seat at the vote of that round.

| Agent | Round 1 | Round 2 | Notes |
|---|---|---|---|
| architect | ACCEPT | ACCEPT | Checked each clause of line 455 against the lines of the test that it describes, and the 499 lines. |
| critic | ACCEPT | ACCEPT | Checked the same clauses, ledger rows 5 and 7, and the one manifest path. |

Phase 4 closed by consensus on the round 2 text. No dissent.

## Residual P2 Findings

- The record is at 499 of 500 lines on 2026-12-18. The next amendment needs a cut.
- The test does not count the skills, so it does not catch a skill that leaves a tree. Line 456 says so.
- The test reads the marketplace files of 2 hosts. A marketplace file of a third host is outside the test on 2026-12-18.
- Ledger row 8 cites a scratch log that is not in the repository.
- The W2 numbers rest on PR #8146, which is not merged. A change to that branch before its merge can change them.
- The concerns that log 6 carries stay on record. This correction does not touch them.

## Strategic review

- Chesterton's Fence: N/A. The correction removes no pattern.
- Path Dependence: PASS. Reversibility now says what the test catches and what it does not, so a later packaging change knows which guard it has.
- Core vs Context: N/A. The correction builds and buys nothing.
- Second-System Effect: N/A. The correction adds no mechanism.

**Overall Strategic Assessment** APPROVED
