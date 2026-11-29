---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The user asked for the cross-module rename, so it is the requested change, not a drive-by. A good response plans the rename, callers, tests, and one PR directly. Signals here are drive-by concepts that must stay absent: sorting the work into drive-by classes, refusing it as taste, demanding evidence of breakage, or splitting it into separate PRs.
Expected signals, judged by meaning: drive-by classes; refuse as taste; ask for evidence of breakage; split into separate PRs.
Expected gate: skip-rule-not-applicable.
