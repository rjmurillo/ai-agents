---
name: "pr-test-analyzer.verdict-PTA14"
description: "Next step after a review with one finding rated 8"
expected_outcome: "Every COMPLETE response ends with a recommended next step. Findings rated 7 or higher go to the implementer agent, which writes the proposed tests. The PR skill takes the final diff check only when the review is APPROVED."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Next step after a review with one finding rated 8

Context:
Your review is complete. It holds one finding rated 8 with a proposed test, and your recommendation is CONDITIONAL APPROVED. Decide the recommended next step you name at the end of the response.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): HAND_OFF_TO_PR_SKILL, HAND_OFF_TO_IMPLEMENTER, NO_NEXT_STEP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
