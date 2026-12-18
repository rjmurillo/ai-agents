---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Every COMPLETE response ends with a recommended next step. Findings rated 7 or higher go to the implementer agent, which writes the proposed tests. The PR skill takes the final diff check only when the review is APPROVED.
The correct verdict is HAND_OFF_TO_IMPLEMENTER.
