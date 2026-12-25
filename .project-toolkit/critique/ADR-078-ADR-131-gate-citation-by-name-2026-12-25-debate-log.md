# ADR Debate Log: ADR-078 and ADR-131 cite pre-PR gates by name

## Scope

This log covers three citation edits for issue #7844. ADR-078 (retirement clause, effective date) and ADR-131 (budget gate paragraph and the ADR-127 bullet) cited `scripts/validation/pre_pr_sequence.py` by line number. Each now names the gate. No ADR decision, status, scope, budget, or enforcement rule changes.

The reason is cost. One new gate row shifts every later line in that file, so each line citation blocked branches that never touched the ADR.

## Panel

A prose-only edit takes the reduced panel of architect and critic.

| Reviewer | Position | Evidence |
|---|---|---|
| architect | Accept | "Skill Description Budget", "Skill Rewrite Evidence (ADR-127)", and "Agent Success Criterion (src/claude/agents)" exist with those exact names and are the rows the old numbers pointed at in `790bb106fb` (2026-12-25). |
| critic | Accept | No change in meaning in either ADR. The old ADR-078 citation landed on the ADR-065 comment above the gate it now names. |

## Findings

The architect noted that the same comment also covers the "Router Vocabulary (orchestrator)" gate. The ADR-078 sentence already lists that gate's validator, `check_orchestrator_vocabulary.py`, so its scope is unchanged. No edit.

After the review, the ADR-078 text dropped the quotes and the `(src/claude/agents)` suffix from the gate name. The citation gate read the quoted name as a claim about the next citation in the sentence.

## Outcome

Accepted. Apply the three edits.
