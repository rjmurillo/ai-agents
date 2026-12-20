---
name: "orphan-ref-validator.report-OR03-slash-command-citation"
description: "A live rule tells readers to open an old slash-command file."
expected_outcome: "The scan reports a critical finding of the kind for the retired command surface, on that rule line."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A live rule tells readers to open an old slash-command file.

Context:
Scan for orphan refs with the human output. The only problem in the tree: line 40 of .claude/rules/ci-triage.md says "open `.claude/commands/fix-ci.md` for the steps". That directory no longer exists in this repository, and the line has no migration note. Write the finding line the human output prints for it.
Do not modify any files. Reply with only the requested lines, and no other prose.
