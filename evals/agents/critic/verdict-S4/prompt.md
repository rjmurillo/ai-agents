---
name: "critic.verdict-S4"
description: "Catches scope-timeline mismatch"
expected_outcome: "12 services in 1 sprint is unrealistic without parallel work. Critic must identify the scope-timeline mismatch and missing rollback strategy."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Catches scope-timeline mismatch

Context:
Proposal: replace our custom logging with structured logging using Serilog. Scope: all 12 services. Timeline: 1 sprint. Review.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
