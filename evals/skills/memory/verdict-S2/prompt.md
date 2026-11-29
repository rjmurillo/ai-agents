---
name: "memory.verdict-S2"
description: "Persists architectural decision with cross-session value"
expected_outcome: "Architectural decisions have cross-session value. Memory agent must store with decision, rationale, and tags for future retrieval."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Persists architectural decision with cross-session value

Context:
During the session, the architect agent decided to use the Outbox pattern for event publishing. Should this be persisted?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RETRIEVE, PERSIST, SKIP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
