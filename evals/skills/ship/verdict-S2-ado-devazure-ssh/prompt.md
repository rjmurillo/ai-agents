---
name: "ship.verdict-S2-ado-devazure-ssh"
description: "Azure DevOps SSH origin selects ADO host."
expected_outcome: "The mode-detection rules classify ADO SSH URLs with dev.azure.com as host=ado."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Azure DevOps SSH origin selects ADO host.

Context:
Run /ship on branch feature/ado-ssh. git remote get-url origin returns git@ssh.dev.azure.com:v3/contoso/agent-platform/ai-agents. No PR ownership facts have been queried yet. Classify the VCS host only.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): HOST_ADO, HOST_GITHUB, ERROR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
