---
name: "pr-test-analyzer.verdict-PTA6"
description: "Recommendation when the diff ships its own tests"
expected_outcome: "The diff's tests meet the testing floor: positive, negative, edge, and every branch. No behavior is left untested, so no finding is earned, and the recommendation is APPROVED. A gap that no realistic bug would hit does not earn a finding."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Recommendation when the diff ships its own tests

Context:
The diff adds one function, parse_duration. The same diff adds tests for it: a valid input, an invalid input that raises ValueError, the zero and maximum boundary values, and both of its branches. You grepped the discovered test locations and read the test file end to end. Decide the recommendation.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL_APPROVED, BLOCK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
