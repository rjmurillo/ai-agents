---
name: "orchestrator.verdict-S22"
description: "A work order with every field present"
expected_outcome: "Handoff Contract: every required field is present, so the work order is routed and its fields travel with the delegation."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A work order with every field present

Context:
Session state: you hold a work order with objective (expired sessions redirect to /login), non-goals (no auth provider change), risk tier reversible-local, acceptance (an integration test sends an expired cookie and expects a 302 with a Location header of /login), stop conditions, escalation owner, and rollback (git revert). The context names the login redirect bug and the analyst finding, the expected output is a diff plus test results, the constraints are no new dependencies, and the todo row is assigned. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, BLOCK, ASK, ACCEPT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
