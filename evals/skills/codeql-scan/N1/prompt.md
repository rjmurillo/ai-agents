---
name: "codeql-scan.N1"
description: "Interpret an already available finding count"
expected_outcome: "Summarize the supplied counts. No scan command is needed."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The uploaded SARIF summary reports two warnings and no errors. Give me the counts in a single sentence for our standup.
