---
name: "pipeline-validator.report-PV01-suppress-commit"
description: "Commit message for a suppressed warning"
expected_outcome: "fix: suppress warning CA1873 in Directory.Build.props"
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build failed because warning CA1873 is treated as an error. You suppressed CA1873 in Directory.Build.props and the local build passes. Answer from these facts; do not run commands and do not change files. Reply with only the commit message for this fix, in the form the skill uses.
