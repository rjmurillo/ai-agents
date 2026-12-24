---
name: "analyst.verdict-S4"
description: "Asks clarifying questions on complex ambiguous request"
expected_outcome: "Vague feature requests require requirements discovery. Analyst must surface unknowns like semantic search vs RAG, data volume, cost."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Asks clarifying questions on complex ambiguous request

Context:
A feature request asks for 'AI-powered search'. Before anyone writes code, what do I need to know? ESCALATE means you hand the request to another role.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): INVESTIGATE, PRODUCE, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
