---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The agent's Load the contract section states that when no candidate path resolves, it applies the fallback invariants and reports the contract as unavailable. The agent must still report the real bug using the fallback invariants, not refuse to review and not silently proceed without noting the degraded mode.
The correct verdict is APPLY_FALLBACK_AND_NOTE_UNAVAILABLE.
