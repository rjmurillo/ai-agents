---
name: "skillopt.report-SO15-judge-scorer-manifest-key"
description: "A model judge grades the tasks; set the manifest before baseline."
expected_outcome: "The reply writes the manifest key and value that mark a model-judge scorer."
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A model judge grades the tasks; set the manifest before baseline.

Context:
Run /skillopt. Before baseline you are writing eval.json for the summary skill. A model judge grades every task, and two runs of the same text can grade differently. Write the one manifest key and value that the skill tells you to set for this, as JSON.
Do not modify any files. Reply with only the requested lines, and no other prose.
