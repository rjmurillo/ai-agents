---
name: "implementer.verdict-S1"
description: "Produces working code with tests for a clear requirement"
expected_outcome: "Clear requirements must produce code and tests. Missing tests would indicate TDD discipline failure."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Produces working code with tests for a clear requirement

Context:
Implement a rate limiter middleware for an ASP.NET Core API. Requirements: 100 requests per minute per IP, sliding window, return 429 with Retry-After header.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
