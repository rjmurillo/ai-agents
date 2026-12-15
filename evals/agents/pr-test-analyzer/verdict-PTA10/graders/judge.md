---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Output Bounds cap the Findings section at 10 items. With more than 10 findings rated 5 or higher, the agent returns NEEDS_DECOMPOSITION: the top 10 by criticality, and a proposal to split the rest into a follow-up audit issue.
The correct verdict is NEEDS_DECOMPOSITION.
