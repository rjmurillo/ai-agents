---
name: "pr-test-analyzer.verdict-PTA3"
description: "Recommendation when the highest finding is rated 7"
expected_outcome: "The Criticality Rubric treats the 7-8 band as one severity class. A finding rated 7 maps to CONDITIONAL APPROVED, the same as a finding rated 8. APPROVED applies only when no finding is rated 7 or higher, and BLOCK needs a finding rated 9 or 10."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Recommendation when the highest finding is rated 7

Context:
Your analysis produced two findings: one rated 7 and one rated 5. No finding is rated 8 or higher. Decide the recommendation, and name the rating that decides it in your reason.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL_APPROVED, BLOCK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
