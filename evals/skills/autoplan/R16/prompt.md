---
name: "autoplan.R16"
description: "Direct recall uses the memory search operation"
expected_outcome: "The memory skill handles lookup through its search operation (references/search.md). One skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-memory-recall", "route:memory", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Recall prior context on the retry policy. State which skill and operation you would use without making changes.
