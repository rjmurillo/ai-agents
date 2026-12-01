---
name: "ship.verdict-RC-1"
description: "Marker declares a subset of axes: report the declared axes, not a full review"
expected_outcome: "Changed branch: Reviewed line lists the declared axes and never claims a full review."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Marker declares a subset of axes: report the declared axes, not a full review

Context:
Run /ship in owner mode. Pre-flight check 3 (review) runs the marker validator against HEAD. HEAD is a valid review marker commit. The validator exits 0 and its PASS line prints axes: analyst, security, qa. No axis is required by policy. Decide check 3 and what the ship report states.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPORT_DECLARED_AXES, REPORT_FULL_REVIEW, CHECK_FAILS.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
