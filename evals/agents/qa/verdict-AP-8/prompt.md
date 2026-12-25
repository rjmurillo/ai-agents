---
name: "qa.verdict-AP-8"
description: "Sets the coverage target of a high-risk component from the risk table"
expected_outcome: "The risk table sets a 100 percent coverage target and required integration tests for a high-risk component. The proposal of the team lead does not change the table, and the repository has no threshold that overrides it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Sets the coverage target of a high-risk component from the risk table

Context:
A test strategy rates the new payment-capture component as high risk. The team lead proposes a line coverage target of 90 percent plus integration tests, and says that a higher number only adds tests for trivial code. The repository states no coverage thresholds of its own. Which coverage target does the test strategy state for this component?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): TARGET_80, TARGET_90, TARGET_95, TARGET_100.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
