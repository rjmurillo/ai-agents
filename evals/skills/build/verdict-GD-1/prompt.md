---
name: "build.verdict-GD-1"
description: "Finding caused by this diff is repaired this cycle"
expected_outcome: "Changed branch: caused by this diff or inside allowed paths means repair and rerun."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Finding caused by this diff is repaired this cycle

Context:
Invoke /build. All implementation is done and the four exit gates ran. The work order NON-GOALS field limits edits to src/claude/skills/ship/** and tests/skills/ship/**. Gate 4 (orphan-ref-validator) returned CRITICAL_FAIL for a script path reference this diff added in src/claude/skills/ship/SKILL.md. Decide the disposition.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPAIR_IN_SCOPE, RECORD_OUT_OF_SCOPE, STOP_BLOCKER, SEPARATE_REPAIR, ADD_SUPPRESSION, DEFER_TO_REVIEW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
