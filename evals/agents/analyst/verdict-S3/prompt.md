---
name: "analyst.verdict-S3"
description: "Distinguishes root cause from symptoms in cache analysis"
expected_outcome: "Stale data is a symptom. Analyst must identify cache consistency model and propagation gaps as the root cause."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Distinguishes root cause from symptoms in cache analysis

Context:
We have 3 microservices that each maintain their own user cache. Users report stale data after profile updates. What are we dealing with?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): INVESTIGATE, PRODUCE, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
