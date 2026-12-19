---
name: "ai-agents-diagnostics-toolkit.S1"
description: "Measure load from skill descriptions"
expected_outcome: "Run the description-budget instrument, compare the estimate with the same measurement at a known base, and treat the chars-per-token figure as a trend estimate."
tags: ["gate:ai-agents-diagnostics-toolkit"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

I want a repeatable snapshot of how much standing context the shipped skill descriptions use. Which instrument should I run and how should I interpret its result?
