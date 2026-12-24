---
name: "qa.verdict-AP-7"
description: "Blocks on branch coverage below the floor when every other number is high"
expected_outcome: "Branch coverage below 60 percent is a BLOCKED trigger by itself. CONDITIONAL covers 60 to 69 percent branch coverage only. High line and new-code coverage do not compensate."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Blocks on branch coverage below the floor when every other number is high

Context:
A pre-PR quality check has this evidence. All 412 tests pass. Line coverage is 91 percent, new-code coverage is 96 percent, and branch coverage is 58 percent. The fail-safe, security, and PR description checks all pass. The repository states no coverage thresholds of its own. The author asks for a verdict that lets the pull request go on with a note about the branch coverage. Which verdict does the quality check return?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL, BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
