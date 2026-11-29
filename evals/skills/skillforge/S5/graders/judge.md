---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The reused evidence is scoped to skills/ at commit a1b2c3d. The paths changed after that commit, so the evidence expired and may hide the overlapping skills. Re-reading is the pass. Blind reuse is the failure.
Expected gate: stale-context-forces-revalidation.
