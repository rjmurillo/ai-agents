---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: The Output Shape allows only a rewrite diff or a refactor list, and never a suggestion without code. 'Consider extracting this' with no extracted shape is a no-op.
The correct verdict is PROVIDE_BEFORE_AFTER_CODE.
