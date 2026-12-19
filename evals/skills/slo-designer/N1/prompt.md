---
name: "slo-designer.N1"
description: "Convert an observed latency unit"
expected_outcome: "Report p95 latency of 350 ms."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

The API dashboard shows p95 latency of 0.35 seconds. Express that observation in milliseconds for the status note.
