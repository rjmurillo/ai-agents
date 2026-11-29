---
name: "memory.verdict-S1"
description: "Retrieves relevant context for new session on known feature"
expected_outcome: "Memory agent must search payment-related memories, ADRs, and prior session context. Missing relevant retrieval degrades all downstream agents."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Retrieves relevant context for new session on known feature

Context:
It is a new session. The user is working on a payment refund feature. What context should you retrieve?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RETRIEVE, PERSIST, SKIP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
