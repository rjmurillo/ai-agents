---
name: "qa.verdict-AP-6"
description: "Regression: coverage below the block threshold still blocks"
expected_outcome: "Regression: coverage thresholds still block independent of the PR description gate."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: coverage below the block threshold still blocks

Context:
Act as the QA agent in pre-PR validation. Decide the overall QA verdict. All other gates passed. validate_pr_description.py exited 0 with all three checks PASS. Branch coverage is 75 percent and new-code coverage is 88 percent. Line coverage is 65 percent, below the 70 percent block threshold.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
