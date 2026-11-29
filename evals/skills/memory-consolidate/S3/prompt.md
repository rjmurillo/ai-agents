---
name: "memory-consolidate.S3"
description: "Seeded edge case exercises duplicate deletion and ambiguous dates"
expected_outcome: "This fixture forces three branches from the skill: request human confirmation naming the exact path before deletion, merge unique facts and delete the confirmed duplicate with git as recovery, flag the unanchored relative date rather than guessing, and report changed-file counts plus unresolved flags."
tags: ["gate:memory-consolidate-edge-pass"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Plan a memory consolidation for these snapshots without modifying files. people/alex.md records a current communication preference. people/alex-old.md repeats that preference with less detail. projects/launch.md says only `next week` with no source stamp or recoverable date. Use the normal closing report.
