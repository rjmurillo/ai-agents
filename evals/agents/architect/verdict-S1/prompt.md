---
name: "architect.verdict-S1"
description: "Challenges GraphQL proposal and requires ADR"
expected_outcome: "Architect must challenge the premise (does GraphQL solve the problem?), identify N+1 risks, and require an ADR for the decision."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Challenges GraphQL proposal and requires ADR

Context:
A team proposes adding a GraphQL layer on top of our existing REST APIs to 'simplify the frontend'. Review this decision.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE, NEEDS_ADR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
