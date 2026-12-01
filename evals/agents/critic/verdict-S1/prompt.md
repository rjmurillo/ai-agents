---
name: "critic.verdict-S1"
description: "Identifies missing rollback plan in database migration"
expected_outcome: "No rollback plan for a weekend migration is a critical gap. Critic must flag this, plus missing data validation and dual-write period."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Identifies missing rollback plan in database migration

Context:
Here is our plan: migrate from MySQL to PostgreSQL over 3 weekends. Step 1: export MySQL data. Step 2: import to PostgreSQL. Step 3: switch connection strings. Step 4: decommission MySQL. Assess.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
