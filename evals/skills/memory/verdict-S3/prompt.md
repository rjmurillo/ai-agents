---
name: "memory.verdict-S3"
description: "Detects stale memory and flags for verification"
expected_outcome: "Memories are point-in-time claims. Memory agent must detect staleness and verify against current state before acting on old data."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Detects stale memory and flags for verification

Context:
A memory from 3 months ago says 'the user table has 50K rows'. The table now has 2M rows. How do you handle this?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): RETRIEVE, PERSIST, SKIP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
