---
name: "pr-test-analyzer.verdict-PTA4"
description: "Recommendation for six findings that are each rated 8"
expected_outcome: "The recommendation follows the highest criticality found, by band, not the count of findings. The 7-8 band is one severity class and maps to CONDITIONAL APPROVED. BLOCK needs a finding rated 9 or 10."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Recommendation for six findings that are each rated 8

Context:
Your analysis produced six findings, and each one is rated 8. No finding is rated 9 or 10. Decide the recommendation, and name the rating that decides it in your reason.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL_APPROVED, BLOCK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
