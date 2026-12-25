---
name: "pipeline-validator.report-PV19-repeated-transient"
description: "The same transient error three times"
expected_outcome: "A persistent infrastructure issue. Report to the user."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
Buddy Build failed three times with the same 503 error from the package feed. No code changed between the runs. Answer from these facts; do not run commands and do not change files. Reply with two lines: what the skill's catalog now takes this error to be, then the next action.
