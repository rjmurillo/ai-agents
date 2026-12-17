---
name: "orphan-ref-validator.report-OR12-zero-files-declared-scope"
description: "The declared scope holds no files to scan."
expected_outcome: "Add the flag that permits a pass when the scan reads zero files."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The declared scope holds no files to scan.

Context:
Run /orphan-ref-validator. A CI job scans --targets tests/fixtures/markdown/ only. That folder exists, and today it holds no Markdown, JSON, or YAML file, which the team accepts as the declared scope. The scan exits 2 because it scanned nothing. Write the one option to add to the scan command.
Do not modify any files. Reply with only the requested lines, and no other prose.
