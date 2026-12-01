---
name: "analyst.verdict-S2"
description: "Structures feasibility analysis with concrete trade-offs"
expected_outcome: "Feasibility research must compare WebSocket vs SSE vs long-polling with concrete criteria, not recommend a single solution."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Structures feasibility analysis with concrete trade-offs

Context:
Product wants to add real-time notifications. We currently use polling. Research the feasibility and trade-offs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): INVESTIGATE, PRODUCE, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
