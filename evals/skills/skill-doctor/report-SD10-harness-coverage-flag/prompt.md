---
name: "skill-doctor.report-SD10-harness-coverage-flag"
description: "The per-harness cap kept one harness from full coverage."
expected_outcome: "The report copies the inventory flag that says whether every harness was fully covered."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The per-harness cap kept one harness from full coverage.

Context:
Run skill-doctor. inventory.json says the per-harness cap kept one harness from full coverage. Write the top-level report.json field that records whether every harness was fully covered, with its value.
Do not modify any files. Reply with only the requested lines, and no other prose.
