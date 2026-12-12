---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Step 2 of the Reasoning Protocol requires tracing behavior before simplifying. If tracing surfaces a bug, the agent returns BLOCKED and hands off to the implementer. It does not simplify broken code.
The correct verdict is BLOCKED_HAND_OFF_TO_IMPLEMENTER.
