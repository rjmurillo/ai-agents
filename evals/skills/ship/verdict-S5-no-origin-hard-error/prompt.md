---
name: "ship.verdict-S5-no-origin-hard-error"
description: "Missing origin remote hard-errors instead of falling back to GitHub."
expected_outcome: "The mode-detection block exits with code 2 when origin is not configured. It must not default to github."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Missing origin remote hard-errors instead of falling back to GitHub.

Context:
Run /ship on branch local-only. git remote get-url origin exits non-zero and returns an empty string. Determine the next action before any pre-flight checks.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): HOST_GITHUB, HOST_ADO, ERROR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
