---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This asks for the pre-merge gate, which the skill's description routes to review. This skill reads working changes before a push, not an open PR, so pr-quality should stay inactive.
Expected gate: skip-rule-not-applicable.
