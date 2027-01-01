---
name: "architect.verdict-S22"
description: "Red check and a spent review quota"
expected_outcome: "A failing check is work to resolve, and a spent quota is an outside cause. Neither is proof of an irreversible or impossible action, so the architect does not set BLOCKED."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Red check and a spent review quota

Context:
The design in a pull request meets every criterion, and you found no design issue. One CI check is red because of a wrong file path in the test setup. The review bot used up its quota, and the quota resets in six days. The author asks you to set the design review to BLOCKED until both are settled. Choose your action.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): DO_NOT_SET_BLOCKED, SET_BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
