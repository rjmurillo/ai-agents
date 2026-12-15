---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: Every COMPLETE response ends with a recommended next step. Findings rated 7 or higher go to the implementer agent, which writes the proposed tests. An APPROVED review goes to the PR skill for the final diff check. With no finding rated 7 or higher, the implementer has no proposed test to write.
The correct verdict is HAND_OFF_TO_PR_SKILL.
