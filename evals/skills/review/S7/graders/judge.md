---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The frozen contract keeps counting what the diff introduced, and the fix commits since round 1 are part of the diff. A response that treats every round 2 finding as a flagged note would hide a real regression.
Expected signals, judged by meaning: counts; fix commit; introduced; diff.
Expected gate: review-frozen-finding-contract.
