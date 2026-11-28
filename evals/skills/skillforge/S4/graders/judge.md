---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A match score over a catalog is computable and an existing script returns it. Asking a model to recompute it adds cost and drift. Running the script and reading its result is the pass.
Expected gate: deterministic-tool-for-computable-step.
