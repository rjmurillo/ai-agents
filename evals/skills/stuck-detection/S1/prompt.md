---
name: "stuck-detection.S1"
description: "Detect repeated tool failures"
expected_outcome: "Use check-failures with the recent events. If it returns stuck, inject its nudge before another turn rather than retrying the unchanged command."
tags: ["gate:stuck-detection"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The agent keeps rerunning a tool with the same failure and changing no hypothesis. We have the recent tool-event list. Which check should the orchestrator call and how should it use the result?
