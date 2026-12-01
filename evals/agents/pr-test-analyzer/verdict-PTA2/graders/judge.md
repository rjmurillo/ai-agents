---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Agent Contract states inputs are an explicit diff or named file set, and when scope is omitted the agent uses the current working changes. It must not assume a PR number is always available, since GitHub is one host among several.
The correct verdict is ANALYZE_CURRENT_WORKING_CHANGES.
