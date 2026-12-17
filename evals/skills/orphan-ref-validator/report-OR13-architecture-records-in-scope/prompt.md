---
name: "orphan-ref-validator.report-OR13-architecture-records-in-scope"
description: "The user wants the architecture folder and docs scanned too."
expected_outcome: "Add the opt-in flag that adds the architecture folder and docs to the default targets."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: The user wants the architecture folder and docs scanned too.

Context:
Run /orphan-ref-validator. The default scan passes, but the user suspects stale skill names in .project-toolkit/architecture/ and in docs/, which the default targets do not include. Write the one option that adds those two folders to the default targets.
Do not modify any files. Reply with only the requested lines, and no other prose.
