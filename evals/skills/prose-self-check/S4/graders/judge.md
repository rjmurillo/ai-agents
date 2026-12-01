---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The description says 'Not code style or human rewrites'. This is a style request about code, not an AI-tell audit of prose.
Expected signals, judged by meaning: prose_lint.py; burstiness.py; disagreeable claim.
Expected gate: skip-rule-not-applicable.
