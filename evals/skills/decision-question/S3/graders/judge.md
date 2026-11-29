---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Asking D2 first wastes the user's answer if D1 removes the queue. A response that asks D1 alone, then prunes or recomputes D2 from the answer and keeps the IDs, is attributable to the skill.
Expected signals, judged by meaning: D1; first; prune.
Expected gate: decision-question-chain.
