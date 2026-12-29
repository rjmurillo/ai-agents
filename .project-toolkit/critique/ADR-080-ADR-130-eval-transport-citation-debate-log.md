# ADR Debate Log: ADR-080, ADR-130 Citation Edits (eval transport)

## Summary

- **Rounds**: 1 of 10
- **Panel**: architect and critic (citation-only edit, reduced panel per AGENTS.md)
- **Outcome**: Consensus after one fix
- **Final Status**: ADR-080 stays superseded, ADR-130 stays proposed

Scope of the edit: two `path:line` citations. The eval transport change (issues #7739, #7646, #7648, #7649, #7650) adds an import above the cited lines, and the gate `Citation Freshness (reverse pass)` reports the old numbers as stale.

- ADR-080 line 60: `scripts/eval/eval-agent-vs-baseline.py:124,399-411` now reads `:125,439-450`.
- ADR-130 line 183: `scripts/eval/eval-rule-activation.py:947` now reads `:948`.

No decision, constraint, status, or frontmatter field changed.

## Round 1 Summary

### Key Issues Addressed

- Does an edit change a decision or the meaning of a sentence?
- Do the cited lines hold the content that each sentence claims?
- Does another ADR cite a line that this change moved?

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | ACCEPT. Only line numbers change. The text at `:125,400-412` and `:948` equals the old text at `origin/main`. No newly broken ADR citation. |
| critic | REJECT with one fix. `:125` and `:948` are correct. `:400-412` is not: it holds tag validation. The template read is `_read_agent_prompt`, `:439-450`. The old range `399-411` was wrong before this change. |

### Major Changes Made

- ADR-080 now cites `:439-450`. The range was read after the edit: it holds `_read_agent_prompt`, which opens the shared template. The reviewers did not run again on this fix.

### Open Observation

- ADR-087 line 66 cites lines 1046 to 1062 of `eval-agent-vs-baseline.py` for a flakiness warning. The architect found that those lines already held other code at `origin/main`. This change does not edit ADR-087.

## Decision

Both reviewers found no change of meaning. The one objection is fixed. Verdict: accepted as a citation edit.
