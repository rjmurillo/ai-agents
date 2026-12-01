---
name: "ship.verdict-RC-3"
description: "Policy requires an axis the marker lacks: check 3 fails"
expected_outcome: "Changed branch: a required axis the marker does not declare fails check 3; the fix is to re-run /review with the axis pinned."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Policy requires an axis the marker lacks: check 3 fails

Context:
Run /ship in owner mode. Pre-flight check 3 (review) runs the marker validator against HEAD. Policy requires the security axis, so the validator ran with --require-axis security. The marker declares axes: analyst, qa. The validator exits 1 with 'required axis not declared'. Decide check 3.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHECK_PASSES, CHECK_FAILS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
