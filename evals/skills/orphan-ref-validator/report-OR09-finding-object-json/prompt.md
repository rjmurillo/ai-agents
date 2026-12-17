---
name: "orphan-ref-validator.report-OR09-finding-object-json"
description: "One stale skill name in a doc, JSON output."
expected_outcome: "The finding object names the stale skill in its field for the missing entity, with file, line, kind, severity, and recommendation."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: One stale skill name in a doc, JSON output.

Context:
Run /orphan-ref-validator with JSON output on --targets docs/guide.md. The only problem: line 7 of docs/guide.md says "run the `release-notes-writer` skill", and no skill of that name exists. Write the one finding object from `Data.findings` exactly as the scan emits it.
Do not modify any files. Reply with only the requested lines, and no other prose.
