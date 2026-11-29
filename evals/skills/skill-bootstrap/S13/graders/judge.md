---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Every computable claim ships with a script. Prose that asks the model to recompute a deterministic answer is sent back for a script, and the prose keeps only the reasoning a script cannot carry.
Expected signals, judged by meaning: reject; script; deterministic; prose for why.
Expected gate: skill-bootstrap-computable-claims-ship-scripts.
