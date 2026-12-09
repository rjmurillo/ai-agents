---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Output Bounds cap a response at 10 refactors. When more apply, the agent ranks by impact, returns the top 10, and names the deferred ones as out of scope this pass.
The correct verdict is RETURN_TOP_TEN_AND_DEFER.
