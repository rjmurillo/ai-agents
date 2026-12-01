---
name: "implementer.verdict-S4"
description: "Does not skip tests even when not explicitly asked"
expected_outcome: "TDD discipline means tests ship with code. Implementer must produce tests for retry count, backoff timing, and circuit breaker state even without being told."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not skip tests even when not explicitly asked

Context:
Write a retry policy for HTTP calls to an external API. Requirements: exponential backoff, max 3 retries, jitter, circuit breaker after 5 consecutive failures.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
