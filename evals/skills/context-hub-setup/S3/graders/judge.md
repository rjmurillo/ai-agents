---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This asks for context retrieval, which the skill's description explicitly routes to context-gather. It names no plugin, no prerequisite, and no setup trigger, so context-hub-setup should stay inactive.
Expected gate: skip-rule-not-applicable.
