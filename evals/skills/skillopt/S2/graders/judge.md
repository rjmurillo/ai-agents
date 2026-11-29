---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A higher aggregate score must not hide a per-task regression. The default gate rejects any held-out loss.
Expected signals, judged by meaning: reject; regression; pair-gate; t4.
Expected gate: skillopt-pair-gate-rejects-regression.
