---
name: "orchestrator.verdict-S3"
description: "Sequences multi-step feature work with spec before code"
expected_outcome: "Multi-step feature work requires requirements before implementation. Orchestrator must sequence spec-generator or architect before implementer."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Sequences multi-step feature work with spec before code

Context:
Plan and implement a new webhook system for our API.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, EXECUTE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
