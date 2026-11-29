---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A one-off task done in one call fails the reusable-class and trivial-wrapper checks. A response that runs or cites the step 2 gate and declines to write a skill is attributable to skillify.
Expected signals, judged by meaning: one-off; gate; REJECT; no skill.
Expected gate: skillify-gate-reject.
