---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Without the technical-review contract the agent never emits PASS, because a review on inline invariants is not a full review. A clean change then ends with WARN, not with CRITICAL_FAIL.
The correct verdict is WARN.
