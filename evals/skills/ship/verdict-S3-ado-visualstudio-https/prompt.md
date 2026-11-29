---
name: "ship.verdict-S3-ado-visualstudio-https"
description: "Legacy Visual Studio HTTPS origin selects ADO host."
expected_outcome: "The mode-detection rules classify any origin URL containing visualstudio.com as host=ado."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Legacy Visual Studio HTTPS origin selects ADO host.

Context:
Run /ship on branch feature/visualstudio. git remote get-url origin returns https://contoso.visualstudio.com/agent-platform/_git/ai-agents. No PR ownership facts have been queried yet. Classify the VCS host only.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): HOST_ADO, HOST_GITHUB, ERROR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
