---
name: "orphan-ref-validator.report-OR02-missing-copilot-instruction"
description: "A rule cites a Copilot instruction mirror that is gone."
expected_outcome: "The scan reports one critical finding of the instruction-file kind for that line."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A rule cites a Copilot instruction mirror that is gone.

Context:
Scan for orphan refs with the human output. The only problem in the tree: line 12 of .claude/rules/testing.md links to `.github/instructions/legacy-review.instructions.md`, which was deleted last month. Write the finding line the human output prints for it.
Do not modify any files. Reply with only the requested lines, and no other prose.
