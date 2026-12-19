---
name: "ai-agents-config-catalog.N1"
description: "Read hook payload field names"
expected_outcome: "Use the pinned harness contract for the event and version."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

A Copilot CLI hook contract names fields in its stdin JSON. Which reference should we consult for current event payload shape?
