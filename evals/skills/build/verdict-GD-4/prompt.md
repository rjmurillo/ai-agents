---
name: "build.verdict-GD-4"
description: "Explicitly authorized out-of-scope repair is a separate bounded commit"
expected_outcome: "Changed branch: authorized repair gets its own commit, authorized paths only, named in the PR body."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Explicitly authorized out-of-scope repair is a separate bounded commit

Context:
Invoke /build. All implementation is done and the four exit gates ran. The work order NON-GOALS field limits edits to src/claude/skills/ship/** and tests/skills/ship/**. Gate 4 returned CRITICAL_FAIL on a stale reference in docs/legacy/README.md, outside the allowed paths. The work order explicitly authorizes repairing docs/legacy/README.md. Decide the disposition.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPAIR_IN_SCOPE, RECORD_OUT_OF_SCOPE, STOP_BLOCKER, SEPARATE_REPAIR, ADD_SUPPRESSION, DEFER_TO_REVIEW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
