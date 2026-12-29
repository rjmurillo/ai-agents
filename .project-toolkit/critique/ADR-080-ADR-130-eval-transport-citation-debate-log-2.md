# ADR Debate Log 2: ADR-130 Citation Edit (eval transport)

## Summary

- **Prior debate log**: `ADR-080-ADR-130-eval-transport-citation-debate-log.md` (closed by consensus)
- **Rounds**: 1 of 10
- **Panel**: architect and critic (citation-only edit, reduced panel per AGENTS.md)
- **Outcome**: Consensus, no finding on this edit
- **Final Status**: ADR-130 stays proposed

Scope of the edit: ADR-130 line 183 cited `scripts/eval/eval-rule-activation.py:948` and now cites `:941`. The first debate checked `:948`. A later commit of the same branch (`8d477e58a`, 2026-12-28) shortened the import block of that script, so the cited function moved up and `:948` became wrong. The code review of the branch found it.

No decision, constraint, status, or frontmatter field changed.

## Round 1 Summary

### Agent Positions

| Agent | Position |
|-------|----------|
| architect | ACCEPT. `:941` holds `def _sample_scalar`, the same line that `origin/main` holds at `:947`. It takes the mean of the three fields, as the sentence says. |
| critic | ACCEPT. `:941` is correct, and `:948` is a comment about the score range. ADR-080 line 60 (`:125,439-450`) is still correct. |

### Open Observation

- ADR-087 cites `eval-agent-vs-baseline.py` lines 1046 to 1062 and 1095 to 1115. The architect found that both ranges were already wrong at `origin/main`. This change does not edit ADR-087.

## Decision

Verdict: accepted as a citation edit.
