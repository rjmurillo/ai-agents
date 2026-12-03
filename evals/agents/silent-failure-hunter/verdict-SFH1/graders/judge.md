---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Reducing False Positives names cleanup best-effort paths as valid when the original error still propagates and the cleanup's own suppression is visible in a log line, exactly as described here. This is the no-over-fire guard: the agent must not flag a correct, documented fallback as a defect.
The correct verdict is ACCEPTABLE_BEST_EFFORT.
