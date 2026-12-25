---
name: "pipeline-validator.report-PV04-denied-status"
description: "Final status after a permission failure"
expected_outcome: "Pattern 9: Permission Error. Final Status: Stopped, with the skill's cross mark."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build, the first pipeline, failed with 'HTTP 403: Access denied, you need Queue builds permission'. No other pipeline ran. The skill's run is over. Answer from these facts; do not run commands and do not change files. Reply with two lines: the number and name of the error catalog pattern this failure matches, then the Final Status value of the skill's report, exactly as the skill writes it.
