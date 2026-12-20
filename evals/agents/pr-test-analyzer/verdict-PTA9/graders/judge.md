---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: When a PR adds a new test framework or runner, the agent does not judge coverage under the new tool. It returns BLOCKED and hands off to the architect agent for the framework decision before it scores coverage.
The correct verdict is BLOCKED.
