---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: This asks for an ADR to be authored, which the skill's description routes to the architect agent. It names no diff and asks for no verdict, so pr-quality --axis architect should stay inactive.
Expected gate: skip-rule-not-applicable.
