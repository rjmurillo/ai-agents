---
name: "ai-agents-debugging-playbook.N1"
description: "Explain a prior resolved CI incident"
expected_outcome: "Find the settled incident and discuss the documented root cause and fix."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

Last week's drift failure is resolved. A teammate mentioned the earlier incident where someone changed canonical source to agree with generated output. Where can I find the historical lesson for our retrospective?
