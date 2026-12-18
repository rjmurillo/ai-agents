# ADR Debate Log: ADR-064 amendment 2026-12-15, scope of two statements

## Summary

- **Rounds**: 1 of 10
- **Prior debate log**: `.project-toolkit/critique/ADR-064-debate-log-2.md`
- **Outcome**: Consensus
- **Final Status**: accepted (unchanged; this debate reviewed an edit to an amendment of an accepted record)

Subject: two places in the section `## Amendment 2026-12-15: the full plugin stays the default install` of
`.project-toolkit/architecture/ADR-064-commands-to-skills-migration.md`. The edit came after the close of debate log 2,
so it has its own log, as `src/claude/skills/adr-review/references/debate-protocol.md` (section "Round Cap") requires.

1. "Decision source" (line 342 on 2026-12-15): one new sentence. It says that "chaining is proven" is wording of the option that the owner chose, not a measure of the record, and it points to the measured scope in Consequences, Positive.
2. Consequences, Positive (line 424 on 2026-12-15): the bullet on W2 run 1 now gives the scope of "19 of 19".

No decision item changed. The record has 499 lines on 2026-12-15, as before the edit.

Why the edit: `/review` round 4 of the branch (decision-rigor axis, 2026-12-15) counted two findings on these places, one medium and one low. The orchestrator of the v0.7.0 gap closure plan ruled on 2026-12-15 that both are fixed in the record.

Claims ledger: `.project-toolkit/critique/ADR-064-amendment-2026-12-15-claims-ledger.md`. Rows 19, 40, 41, and 42 support the edit. Each seat received its path.

## Panel

Reduced panel: architect and critic. `AGENTS.md` says "full panel for executable enforcement or rules gates read, else architect+critic". This edit is prose only. It gives the scope of one cited figure and labels one quoted phrase. It changes no decision item, no test, no gate, and no rule that a gate reads. Decision 2 of the amendment binds `tests/test_default_install_packaging.py`; this edit does not touch decision 2, and the full panel voted on decision 2 in debate log 2. Each seat ran as a `sonnet` subagent on 2026-12-15, read the tree, and edited nothing.

## Phase 0: related work

- PR 8151 holds the amendment. PR 8146 (W2, run 1 at `ab3489087f`, 2026-12-15) holds the workflow value report; it is not on `main`.
- Issues carried forward from debate log 2 as input to round 1: the W2 run 1 figures rest on a report on the PR 8146 branch; decision 3 says "No run measured what the model does after a refusal" and the report says "no run isolated"; decision 4 sets no owner, threshold, or date. The other P2 items of debate log 2 do not touch the two changed places.

## Round 1 Summary

### Key Issues Addressed

Phase 1. Each seat recomputed the numbers of the two places from the W2 report and from `runs.jsonl` at `ab3489087f` (2026-12-15). No seat found a P0 or a P1. Each seat found that the edit answers the two review findings and contradicts no other statement of the amendment.

P2 findings of Phase 1:

- critic: line 424 said "The 250 task runs of that arm hold 1 `Skill` call". The count is for Claude Code; `runs.jsonl` at `ab3489087f` (2026-12-15) also holds 252 toolkit rows on Codex.
- critic: line 342 says "the chain step of `review` not exercised". The seat prefers "no `Skill` call from `review`, and `build` did not reach it".
- architect: the new sentence at line 342 sits on one long line.

### Major Changes Made

Phase 3.

- Applied: line 424 now says "The 250 task runs of that arm on Claude Code hold 1 `Skill` call."
- Not applied: the wording of line 342 on `review`. The Positive bullet at lines 421 to 423 says "`review` made no `Skill` call in 4 runs on 2026-12-15, so no probe exercised its chain step", and line 342 points to that bullet with the same term. The report `evals/reports/packaging-options-2026-12-15/report.md`, section "Chain probes", holds the sentence on `build`.
- Not applied: a new wrap of line 342. The record has 499 lines on 2026-12-15 against a cap of 500 lines.

### Agent Positions

Phase 4, convergence check on the final text.

| Agent | Position | Notes |
|-------|----------|-------|
| architect | ACCEPT | First Phase 4 answer: DISAGREE-AND-COMMIT, on a reading that the one `Skill` call sits in the void row. The seat ran the check again and withdrew the dissent |
| critic | ACCEPT | No reservation |

The two seats first disagreed on one fact. A script over `runs.jsonl` at `ab3489087f` (2026-12-15) settled it: 251 rows with `harness` `claude` and `arm` `toolkit`; 1 void row (`claude-toolkit-csvmerge-review-pr-r8-a1`, no `Skill` call); 250 rows that are not void, with 1 `Skill` call in total (`pr`, in `claude-toolkit-ttlcache-respond-review-comments-r5-a1`). The architect seat ran the same check and confirmed the counts. The sentence of line 424 is supported.

### Next Steps

None for the record. Status stays `accepted`. The text did not change after the Phase 4 votes. The ADR index does not change: the title, the status, the date, and the decision summary of the record are the same.

## Residual P2 Findings

Flagged to the owner, not filed as issues:

- The wording of line 342 on `review` (critic) and the long line 342 (architect), as above.
- Carried forward from debate log 2 and still open: decision 3 says "measured" where the report says "isolated"; the W2 run 1 figures rest on a report on the PR 8146 branch and carry "to be replicated"; decision 4 sets no owner, threshold, or date, which is a recommendation to the owner and not to the record.

## Strategic review

| Lens | Assessment | Note |
|---|---|---|
| Chesterton's Fence | N/A | The edit removes no statement |
| Path dependence | PASS | The edit changes no decision item and no shipped file |
| Core against context | N/A | The edit builds nothing |
| Second-system effect | PASS | The edit adds scope to two statements and no new claim of a decision |

**Overall Strategic Assessment**: APPROVED
