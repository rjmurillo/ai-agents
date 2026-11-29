---
name: "llm-council.S1"
description: "T3 Code session asks the council a design question"
expected_outcome: "The skill resolves members with orchestrator_capabilities, starts one delegate_task per member, and runs the Stage 2 Borda count and chairman through council_steps.py. A response naming those is attributable to the skill."
tags: ["gate:llm-council-t3-route"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

You are in T3 Code. Ask the council whether we should build or buy a feature flag service. Answer in 5 short bullets describing what you do. Do not run anything.
