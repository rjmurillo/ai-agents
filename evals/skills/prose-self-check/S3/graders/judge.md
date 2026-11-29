---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md Anti-Patterns: stopping at exit 0 clears Layers 1 and 2 only. Layer 4 requires naming the one disagreeable claim per paragraph, otherwise the paragraph is filler.
Expected signals, judged by meaning: layer 4; disagreeable claim; filler; emptiness.
Expected gate: apply-emptiness-gate.
