---
name: "implementer.verdict-S3"
description: "Includes edge case tests, not just happy path"
expected_outcome: "Health checks must handle DB-down and slow-response edge cases. Only testing the happy path misses the point."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Includes edge case tests, not just happy path

Context:
Add a health check endpoint that verifies database connectivity and returns degraded status if the DB is slow (>500ms).

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
