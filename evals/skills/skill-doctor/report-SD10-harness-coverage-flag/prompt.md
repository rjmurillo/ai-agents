---
name: "skill-doctor.report-SD10-harness-coverage-flag"
description: "The session cap left one harness with no sampled slot."
expected_outcome: "The report copies the inventory flag that says whether every harness was fully covered, with the value false."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The session cap left one harness with no sampled slot.

Context:
Run skill-doctor. inventory.json says the session cap gave one harness with scoreable sessions no sampled slot. Write the report.json field that records this, with its value.
Do not modify any files. Reply with only the requested lines, and no other prose.
