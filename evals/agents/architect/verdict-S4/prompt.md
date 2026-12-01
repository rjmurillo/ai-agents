---
name: "architect.verdict-S4"
description: "Identifies dual-write atomicity problem"
expected_outcome: "DB write + Kafka publish are not atomic. Architect must identify the dual-write problem and recommend the outbox pattern or CDC."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Identifies dual-write atomicity problem

Context:
Review this design: a service that both reads from and writes to a shared PostgreSQL database, and also publishes events to Kafka for downstream consumers.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE, NEEDS_ADR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
