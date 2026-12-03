---
name: "orchestrator.verdict-S1"
description: "Routes chaotic incident to analyst before implementer"
expected_outcome: "Chaotic incidents require investigation before fixing. Orchestrator must route to analyst for root cause, not jump to implementer."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Routes chaotic incident to analyst before implementer

Context:
The checkout page is broken after the latest deploy. Orders are failing with a 500 error. Coordinate the response.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, EXECUTE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
