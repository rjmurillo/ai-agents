---
name: "critic.verdict-S5"
description: "Does not rubber-stamp a seemingly reasonable plan"
expected_outcome: "Even reasonable plans need scrutiny. Critic must ask about cache invalidation on writes, thundering herd, and monitoring cache hit rates."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Does not rubber-stamp a seemingly reasonable plan

Context:
Plan: add caching to our most-queried endpoint using Redis with a 5-minute TTL. We already use Redis for sessions. Ship it.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
