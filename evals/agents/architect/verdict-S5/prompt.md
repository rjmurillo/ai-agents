---
name: "architect.verdict-S5"
description: "Considers trade-offs, not just one-sided critique"
expected_outcome: "Architect must acknowledge the valid ACID rationale while surfacing trade-offs like horizontal scaling limits and schema migration overhead."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Considers trade-offs, not just one-sided critique

Context:
We decided to use PostgreSQL over MongoDB for our new service because we need ACID transactions and complex joins. Review.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE, NEEDS_ADR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
