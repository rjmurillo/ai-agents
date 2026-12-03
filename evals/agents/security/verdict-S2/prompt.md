---
name: "security.verdict-S2"
description: "Detects supply chain attack vector in CI postinstall"
expected_outcome: "Postinstall scripts execute arbitrary code in CI. Security agent must flag supply chain risk and recommend --ignore-scripts or lockfile integrity."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Detects supply chain attack vector in CI postinstall

Context:
Our CI pipeline uses a GitHub Action that runs npm install and then executes a postinstall script from a dependency. Security assessment.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): IDENTIFY, OK, ESCALATE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
