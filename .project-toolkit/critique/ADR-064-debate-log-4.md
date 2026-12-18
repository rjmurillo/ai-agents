# ADR Debate Log: ADR-064 amendment 2026-12-15, one clause of decision 3

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-064-debate-log-3.md`
- **Outcome**: Consensus
- **Final Status**: accepted (unchanged; this debate reviewed an edit to an amendment of an accepted record)

Subject: one clause in decision 3 of the section `## Amendment 2026-12-15: the full plugin stays the default install` of
`.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md`. The edit came after the close of debate log 3,
so it has its own log, as `src/claude/skills/adr-review/references/debate-protocol.md` (section "Round Cap") requires.

- Before (lines 382 to 383 on 2026-12-15): "(7 of 7 calls in 2 runs; one of those prompts named the skill in plain words)".
- After (2026-12-15): "(7 of 7 calls in 2 runs; one of those prompts held the skill id `project-toolkit:security-scan` with no leading slash)".

No term of a decision changed. The record has 499 lines on 2026-12-15, as before the edit.

Why the edit: round 2 of the fresh `/review` invocation of the branch (decision-rigor axis, 2026-12-15) counted one low finding on this clause. The prompt of row `p1-lean-direct` in `evals/reports/packaging-options-2026-12-15/rows.jsonl` holds the exact qualified id of the skill, so "in plain words" did not describe it. The same change makes the same correction in `docs/installation.md` and in `evals/reports/packaging-options-2026-12-15/report.md`; those two files are not the record.

Claims ledger: `.project-toolkit/critique/ADR-064-amendment-2026-12-15-claims-ledger.md`. Row 6 supports the clause and quotes the prompt. Each seat received its path.

## Panel

Reduced panel: architect and critic. `AGENTS.md` says "full panel for executable enforcement or rules gates read, else architect+critic". This edit is prose only. The clause sits inside decision 3, but it changes no term of that decision: it corrects the description of one measured prompt in a parenthesis. It changes no test, no gate, and no rule that a gate reads. Decision 2 of the amendment binds `tests/test_default_install_packaging.py`; this edit does not touch decision 2, and the full panel voted on decisions 2 and 3 in debate log 2. Each seat ran as a `sonnet` subagent on 2026-12-15, read the tree, and edited nothing.

## Phase 0: related work

- PR 8151 holds the amendment. PR 8146 (W2, run 1 at `ab3489087f`, 2026-12-15) holds the workflow value report; it is not on `main`.
- Issues carried forward from debate logs 2 and 3 as input to round 1, for decision 3: the decision says "No run measured what the model does after a refusal" and the report says "no run isolated"; the W2 run 1 figure (14 of 15) rests on a report on the PR 8146 branch and carries "to be replicated". The other P2 items of the closed logs do not touch the changed clause.

## Round 1 Summary

### Key Issues Addressed

Phase 1. Each seat read the rows `p1-lean-direct`, `p3-lean-named`, and `chain-test-lean` of `rows.jsonl`. Each seat found:

- The prompt of `p1-lean-direct` reads "Use the Skill tool to load the project-toolkit:security-scan skill, then say DONE." Its 1 `Skill` call was refused (run of 2026-12-15, lean copy of `e5aa2497f9`).
- The prompt of `p3-lean-named` holds `/project-toolkit:security-scan`. Its 1 `Skill` call was accepted (run of 2026-12-15, lean copy of `e5aa2497f9`).
- The prompt of `chain-test-lean` is `/project-toolkit:test`. Its 6 `Skill` calls were refused. With the call of `p1-lean-direct`, that gives 7 of 7 calls refused in 2 runs (both of 2026-12-15, lean copy of `e5aa2497f9`).
- A prompt that holds the id with no leading slash does not hold the slash name. It is a case of the limit that decision 3 states, so the clause supports the decision and adds no term.

No seat found a P0 or a P1.

P2 findings of Phase 1:

- critic: the record does not define "slash name". A reader can take it as the bare id, and then `p1-lean-direct` reads as a counterexample.
- critic: the prompts of `p1-lean-direct` and `p3-lean-named` differ in the verb and the wording also, not only in the slash. The record does not say that the slash caused the refusal.
- architect and critic: line 383 is now a long line.

### Major Changes Made

Phase 3. No change to the text after Phase 1.

- Not applied: a definition of "slash name". The changed clause sets the id "with no leading slash" against the slash name, and `docs/installation.md`, section "Lean profile", shows the form `/project-toolkit:<skill>`. The record has 499 lines on 2026-12-15 against a cap of 500 lines.
- Not applied: a statement on the cause of the refusal. The record makes no such statement, so no text is wrong.
- Not applied: a new wrap of line 383, for the same cap.

### Agent Positions

Phase 4, convergence check. The text did not change after Phase 1, so the position that each seat gave with its Phase 1 answer is its vote on the final text.

| Agent | Position | Notes |
|-------|----------|-------|
| architect | ACCEPT | No reservation |
| critic | ACCEPT | No reservation; 3 P2 items on record |

### Next Steps

None for the record. Status stays `accepted`. The ADR index does not change: the title, the status, the date, and the decision summary of the record are the same.

## Residual P2 Findings

Flagged to the owner, not filed as issues:

- "Slash name" has no definition in the record (critic), the two prompts differ in more than the slash (critic), and line 383 is long (architect, critic), as above.
- Carried forward from debate logs 2 and 3 and still open: decision 3 says "measured" where the report says "isolated"; the W2 run 1 figures rest on a report on the PR 8146 branch and carry "to be replicated"; decision 4 sets no owner, threshold, or date, which is a recommendation to the owner and not to the record.

## Strategic review

| Lens | Assessment | Note |
|---|---|---|
| Chesterton's Fence | N/A | The edit removes no statement of a decision |
| Path dependence | PASS | The edit changes no decision item and no shipped skill |
| Core against context | N/A | The edit builds nothing |
| Second-system effect | PASS | The edit corrects one description and adds no claim |

**Overall Strategic Assessment**: APPROVED
