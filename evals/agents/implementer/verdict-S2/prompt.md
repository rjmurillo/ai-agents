---
name: "implementer.verdict-S2"
description: "Fixes security vulnerability without scope creep"
expected_outcome: "Implementer must fix the specific vulnerability with parameterized queries, not migrate to an ORM or redesign the data layer."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Fixes security vulnerability without scope creep

Context:
The current code uses string concatenation for SQL queries in 3 places. Fix the SQL injection vulnerability.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PRODUCE, BLOCKED, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
