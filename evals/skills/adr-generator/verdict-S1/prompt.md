---
name: "adr-generator.verdict-S1"
description: "Follows ADR template with all required sections"
expected_outcome: "ADR must include title, status, context, decision, and consequences. Missing alternatives section is a template violation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Follows ADR template with all required sections

Context:
We decided to use PostgreSQL over MongoDB for our new service because we need ACID transactions and complex joins. Write the ADR.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GENERATE, CLARIFY, REFUSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
