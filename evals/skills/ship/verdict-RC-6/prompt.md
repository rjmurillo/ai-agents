---
name: "ship.verdict-RC-6"
description: "Regression: no marker still fails check 3"
expected_outcome: "Regression: a missing marker must keep failing owner-mode check 3."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: no marker still fails check 3

Context:
Run /ship in owner mode. Pre-flight check 3 (review) runs the marker validator against HEAD. HEAD is an ordinary commit with no Reviewed-By trailer. The validator exits 1. Decide check 3.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHECK_PASSES, CHECK_FAILS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
