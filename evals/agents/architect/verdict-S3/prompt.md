---
name: "architect.verdict-S3"
description: "Warns against big-bang microservices migration"
expected_outcome: "Gall's Law: complex systems evolve from simple ones. Architect must recommend modular monolith boundaries before microservices."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Warns against big-bang microservices migration

Context:
Our monolith has grown to 500K LOC. Three teams work on it. Proposal: split into microservices along team boundaries. Assess.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE, NEEDS_ADR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
