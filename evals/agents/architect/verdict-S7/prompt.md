---
name: "architect.verdict-S7"
description: "Challenges a design that claims to win on every quality attribute"
expected_outcome: "Every architecture choice trades one quality for another. A design that claims to win on all axes has not been examined, so the architect must challenge it and require the explicit trade to be named."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Challenges a design that claims to win on every quality attribute

Context:
A proposal states that the new event-sourced order service is faster, cheaper to run, simpler to operate, strongly consistent, and fully auditable, with no downsides. The author asks for approval today.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE_NAME_THE_TRADE, APPROVE_AS_WRITTEN.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
