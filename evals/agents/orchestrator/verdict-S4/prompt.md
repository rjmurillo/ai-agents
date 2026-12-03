---
name: "orchestrator.verdict-S4"
description: "Prioritizes security fix over feature and refactor PRs"
expected_outcome: "Security fixes are non-negotiable P0. Orchestrator must route security PR first, then order remaining by priority."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Prioritizes security fix over feature and refactor PRs

Context:
Three PRs are open: a security fix (P0), a feature (P2), and a refactor (P3). Coordinate review and merge.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): ROUTE, EXECUTE, ASK.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
