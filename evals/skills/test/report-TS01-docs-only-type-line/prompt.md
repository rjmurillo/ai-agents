---
name: "test.report-TS01-docs-only-type-line"
description: "Documentation-only diff on an own branch."
expected_outcome: "The diff classification line reads DOCS and lists gate 5 only."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Documentation-only diff on an own branch.

Context:
Run /test. The branch diff against main changes docs/guide.md, docs/setup.rst and notes.txt. Nothing else changed. Write the line you print after you classify the diff.
Do not modify any files. Reply with only the requested lines, exactly as the test skill writes them, and no other prose.
