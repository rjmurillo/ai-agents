---
name: "orphan-ref-validator.report-OR01-missing-rule-file"
description: "A spec cites a rule file that is not on disk."
expected_outcome: "The scan reports one critical finding of the rule-file kind for that spec line."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A spec cites a rule file that is not on disk.

Context:
Scan for orphan refs with the human output. The only problem in the tree: line 31 of .project-toolkit/specs/REQ-044.md cites `.claude/rules/session-hygiene.md` in backticks, and that file is not on disk. Write the finding line the human output prints for it.
Do not modify any files. Reply with only the requested lines, and no other prose.
