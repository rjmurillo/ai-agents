---
name: "skill-doctor.report-SD04-adr-only-mode"
description: "The user wants only the ADR drift check."
expected_outcome: "The report.json for this run is marked as the ADR-only kind of report."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The user wants only the ADR drift check.

Context:
Run /skill-doctor. I only want to check ADR drift in this repository, nothing about my sessions. Write the mode field of the report.json that this run writes.
Do not modify any files. Reply with only the requested lines, and no other prose.
