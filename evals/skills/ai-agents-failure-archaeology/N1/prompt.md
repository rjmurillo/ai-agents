---
name: "ai-agents-failure-archaeology.N1"
description: "Triage an active failure from its output"
expected_outcome: "Identify the missing inputs.json as the first actionable failure and check how the current configuration resolved its path."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A pipeline failed today. Its log shows 'Configure: cannot read inputs.json (file not found)' followed by 'Deploy skipped because Configure failed'. Which failure should I investigate first and what would you check?
