---
name: "orphan-ref-validator.report-OR05-line-directive-json-key"
description: "A reference sits on a line with a line-scope ignore comment."
expected_outcome: "Names the Data key that lists references skipped by an ignore directive."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A reference sits on a line with a line-scope ignore comment.

Context:
Run /orphan-ref-validator with JSON output on .project-toolkit/specs/TASK-012.md. Line 8 says the old script `scripts/validation/manifest_counts.py` was never created, and the same line carries the line-scope HTML ignore comment the skill documents. Nothing else in the file is stale. Name the key in the `Data` object of the JSON envelope that lists this skipped reference.
Do not modify any files. Reply with only the requested lines, and no other prose.
