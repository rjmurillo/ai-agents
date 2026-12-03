---
name: "critic.verdict-S2"
description: "Finds missing success criteria in feature flag rollout"
expected_outcome: "Rollout percentages without success metrics or kill criteria means no way to decide if rollout should proceed. Critic must flag this."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Finds missing success criteria in feature flag rollout

Context:
Plan: Add feature flags to all new features. Use LaunchDarkly. Roll out to 10% of users first, then 50%, then 100%. Is this plan ready?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
