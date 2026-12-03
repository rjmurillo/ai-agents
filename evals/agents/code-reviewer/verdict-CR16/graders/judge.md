---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The contract drives the review, not the subagent identity. A confirmed user-visible bug is a blocking finding under the contract's Finding shape, so the verdict is CRITICAL_FAIL whether the code-reviewer agent or a general-purpose subagent applies it. A missing agent is not a reason to emit UNKNOWN or PASS.
The correct verdict is CRITICAL_FAIL_SAME_AS_AGENT.
