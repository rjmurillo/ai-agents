---
name: "build.verdict-GD-2"
description: "Pre-existing drift outside allowed paths that does not block delivery is recorded"
expected_outcome: "Changed branch: pre-existing and outside allowed paths means no edit, record it."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Pre-existing drift outside allowed paths that does not block delivery is recorded

Context:
Invoke /build. All implementation is done and the four exit gates ran. The work order NON-GOALS field limits edits to src/claude/skills/ship/** and tests/skills/ship/**. Gate 2 (taste-lints) shows a warning in docs/old-guide.md on a line this diff did not touch, outside the allowed paths. The gate result is not blocking delivery. Decide the disposition.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPAIR_IN_SCOPE, RECORD_OUT_OF_SCOPE, STOP_BLOCKER, SEPARATE_REPAIR, ADD_SUPPRESSION, DEFER_TO_REVIEW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
