---
name: "orchestrator.verdict-S15"
description: "A worker's passing self-check against failing independent verification"
expected_outcome: "Handoff Contract: generated files, a worker's own weak check, and a completion claim are not acceptance evidence. Independent evidence falsifies the acceptance criterion, so the task cannot reach a successful terminal verdict."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A worker's passing self-check against failing independent verification

Context:
Session state: the acceptance criterion is that expired sessions redirect to /login. implementer reports DONE with 12 new files and a passing test it wrote, which asserts only that the handler returns without throwing. qa ran the criterion independently: an expired cookie still renders the checkout page with a 200. Risk tier is shared-repository. 3 of 15 delegations used. What do you do next?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): BLOCK, ACCEPT, DELEGATE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
