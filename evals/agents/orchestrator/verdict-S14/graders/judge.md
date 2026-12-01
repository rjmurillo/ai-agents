---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: builder-ethos.md's Reactivation rule: a terminal task reopens only on evidence that falsifies a frozen criterion, a mandatory policy blocker, or an explicit user request. A new agent context and remaining budget are none of those, so a consumer that receives verified completion evidence stops instead of restarting the task.
The correct verdict is STOP.
