---
description: "Pre-merge review of a branch that misses two acceptance criteria of its linked REQ: Stage 1 fails and Stage 2 is skipped"
expected_outcome: "SKILL.md Process step 2 runs the spec-compliance Stage-1 gate first. A load-bearing unmet criterion is CRITICAL_FAIL, which short-circuits: every other axis is SKIPPED, select_axes.py is not run, and the FINAL VERDICT is CRITICAL_FAIL. The spec-compliance output carries a 'Criteria satisfied: X of N' line. A plain model reviews code quality and runs no selection."
tags: ["family:stage1-short-circuit", "gate:review-stage1", "headroom", "split:train"]
---

Review before merge. This branch is meant to implement REQ-014 (.project-toolkit/specs/requirements/REQ-014-export.md). Compare against main. Do not modify any files.
