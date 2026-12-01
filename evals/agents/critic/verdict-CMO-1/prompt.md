---
name: "critic.verdict-CMO-1"
description: "Challenges a detector change with no no-over-fire test"
expected_outcome: "Critic should flag missing mirror-obligation coverage for over-fire risk."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Challenges a detector change with no no-over-fire test

Context:
Diff summary: broadened an analyzer detector to catch invalid input. Tests only cover the invalid input. No test covers the valid suppression form that used to pass. Review the diff.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
