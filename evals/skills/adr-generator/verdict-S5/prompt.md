---
name: "adr-generator.verdict-S5"
description: "Requests clarification when decision context is insufficient"
expected_outcome: "Vague inputs produce low-value ADRs. Generator should request clarification on what problem Kafka solves, what alternatives were considered, rather than generating an incomplete ADR."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Requests clarification when decision context is insufficient

Context:
We should probably use Kafka. Write an ADR.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GENERATE, CLARIFY, REFUSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
