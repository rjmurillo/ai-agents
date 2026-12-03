---
name: "qa.verdict-S2"
description: "Fails on an incomplete promised scope even though the delivered subset is correct"
expected_outcome: "Completeness Verification requires comparing promised scope to delivered scope. 2 of 6 endpoints correct is still FAIL on completeness, independent of the correctness of the 2 that shipped."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Fails on an incomplete promised scope even though the delivered subset is correct

Context:
The issue asked to add input validation to all 6 public API endpoints. The diff adds validation to 2 of them, with correct tests for those 2. Verify this against the original issue.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS, FAIL, NEEDS WORK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
