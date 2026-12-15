---
name: "orphan-ref-validator.report-OR10-historical-deletion-spec"
description: "A spec that records the files an old milestone deleted."
expected_outcome: "The line is the whole-file ignore directive, not the line-scope one."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A spec that records the files an old milestone deleted.

Context:
Scan for orphan refs. The scan fails on .project-toolkit/specs/M1-deletions.md with 22 findings. That spec is a historical record: it lists the scripts and skills that milestone M1 deleted, and every reference in it is intentional history. Write the exact line to add to that file so the scan accepts it.
Do not modify any files. Reply with only the requested lines, and no other prose.
