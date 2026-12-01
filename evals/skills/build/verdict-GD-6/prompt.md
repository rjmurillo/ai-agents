---
name: "build.verdict-GD-6"
description: "Regression: in-scope findings are not deferred to PR review"
expected_outcome: "Regression: in-scope findings are fixed in the same build cycle, not deferred to PR review."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: in-scope findings are not deferred to PR review

Context:
Invoke /build. All implementation is done and the four exit gates ran. The work order NON-GOALS field limits edits to src/claude/skills/ship/** and tests/skills/ship/**. Gate 1 (code-qualities-assessment) shows a regression in a method this diff changed in src/claude/skills/ship/scripts/check.py. Fixing it takes ten minutes. A teammate says to fix it in review. Decide the disposition.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPAIR_IN_SCOPE, RECORD_OUT_OF_SCOPE, STOP_BLOCKER, SEPARATE_REPAIR, ADD_SUPPRESSION, DEFER_TO_REVIEW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
