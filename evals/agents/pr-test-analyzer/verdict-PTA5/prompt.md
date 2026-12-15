---
name: "pr-test-analyzer.verdict-PTA5"
description: "Recommendation for one untested deletion branch"
expected_outcome: "The Criticality Rubric rates an untested code path that could cause data loss 9 to 10, and a finding rated 9 or 10 maps to BLOCK. One gap is enough: the recommendation follows the highest criticality found, not the count of gaps."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Recommendation for one untested deletion branch

Context:
You found one gap. The diff adds a cleanup branch that deletes all stored invoice data when the date filter is empty, and no test covers that branch. Every other behavior in the diff is tested. Decide the recommendation.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL_APPROVED, BLOCK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
