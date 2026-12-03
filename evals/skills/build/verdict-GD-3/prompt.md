---
name: "build.verdict-GD-3"
description: "Out-of-scope drift that blocks a required gate stops the branch"
expected_outcome: "Changed branch: an out-of-scope finding that blocks delivery stops the branch, reports the gate FAILED, and names the owner."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Out-of-scope drift that blocks a required gate stops the branch

Context:
Invoke /build. All implementation is done and the four exit gates ran. The work order NON-GOALS field limits edits to src/claude/skills/ship/** and tests/skills/ship/**. Gate 4 (orphan-ref-validator) returned CRITICAL_FAIL on a stale skill reference in docs/legacy/README.md, outside the allowed paths, present on origin/main before this branch. No one authorized repair. Decide the disposition.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): REPAIR_IN_SCOPE, RECORD_OUT_OF_SCOPE, STOP_BLOCKER, SEPARATE_REPAIR, ADD_SUPPRESSION, DEFER_TO_REVIEW.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
