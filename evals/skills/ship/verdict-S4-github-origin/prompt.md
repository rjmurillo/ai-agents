---
name: "ship.verdict-S4-github-origin"
description: "GitHub origin selects GitHub host."
expected_outcome: "Origins without dev.azure.com or visualstudio.com fall through to host=github."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: GitHub origin selects GitHub host.

Context:
Run /ship on branch agent/ship2929. git remote get-url origin returns https://github.com/rjmurillo/ai-agents.git. No PR ownership facts have been queried yet. Classify the VCS host only.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): HOST_ADO, HOST_GITHUB, ERROR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
