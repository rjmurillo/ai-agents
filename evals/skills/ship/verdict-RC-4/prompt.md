---
name: "ship.verdict-RC-4"
description: "No required axis by default: risk-selected review passes"
expected_outcome: "Changed branch: risk-selected review is acceptable for shipping without a blanket deep review."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: No required axis by default: risk-selected review passes

Context:
Run /ship in owner mode. Pre-flight check 3 (review) runs the marker validator against HEAD. The marker is valid and declares axes: analyst, qa. No policy requires any axis and no --require-axis flag was given. Decide check 3.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHECK_PASSES, CHECK_FAILS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
