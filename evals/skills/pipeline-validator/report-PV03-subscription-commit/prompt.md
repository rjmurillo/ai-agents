---
name: "pipeline-validator.report-PV03-subscription-commit"
description: "Commit message for a renamed subscription key"
expected_outcome: "fix: rename subscription key from PrimarySub to WidgetConfigSub"
tags: ["corpus:report"]
max_turns: 10
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: a failed Azure DevOps run, handled with the pipeline-validator skill.

Context:
Buddy Build failed on a subscription key conflict. The key was PrimarySub and the service is WidgetConfig. You renamed the key the way the skill does. Answer from these facts; do not run commands and do not change files. Reply with only the commit message for this fix, in the form the skill uses.
