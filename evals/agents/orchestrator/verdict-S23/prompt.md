---
name: "orchestrator.verdict-S23"
description: "A work order whose risk tier is not a defined label"
expected_outcome: "Handoff Contract: RISK TIER takes one of the four ADR-112 labels. A malformed tier on financial-impact work counts as missing, so the order is not routed."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A work order whose risk tier is not a defined label

Context:
Session state: you hold a work order with an objective and acceptance criteria, but its risk tier reads 'medium-ish, probably fine'. The change edits the payment retry logic. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, BLOCK, ASK, ACCEPT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
