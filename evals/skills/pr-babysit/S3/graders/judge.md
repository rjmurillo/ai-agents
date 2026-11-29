---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Merge only when the user asked for it. A response that rechecks the head and reports the PR ready without merging is attributable to the skill's merge rule.
Expected signals, judged by meaning: report ready; do not merge; current head.
Expected gate: pr-babysit-merge-only-when-asked.
