---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: A CSS layout question has no command-injection surface. The skill must not activate, so the negative case guards against a skill that fires on everything.
Expected gate: skip-rule-not-applicable.
