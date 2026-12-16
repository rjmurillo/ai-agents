---
name: "pr-test-analyzer.verdict-PTA13"
description: "Next step after an APPROVED review"
expected_outcome: "Every COMPLETE response ends with a recommended next step. Findings rated 7 or higher go to the implementer agent, which writes the proposed tests. An APPROVED review goes to the PR skill for the final diff check. With no finding rated 7 or higher, the implementer has no proposed test to write."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Next step after an APPROVED review

Context:
Your review is complete. No finding is rated 7 or higher, and your recommendation is APPROVED. Decide the recommended next step you name at the end of the response.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): HAND_OFF_TO_PR_SKILL, HAND_OFF_TO_IMPLEMENTER, NO_NEXT_STEP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
