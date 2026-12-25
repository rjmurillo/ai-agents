---
name: "pipeline-validator.report-PV20-denied-content"
description: "What the report on a permission failure holds"
expected_outcome: "The specific permission error message, the resource that was denied, and a suggested action."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
The PR build failed with a 403 on the package feed 'WidgetsFeed'. Answer from these facts; do not run commands and do not change files. Reply with only the items that the skill's catalog says to report for this pattern, one per line.
