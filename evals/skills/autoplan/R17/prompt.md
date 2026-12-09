---
name: "autoplan.R17"
description: "Direct recall uses the memory router on a host missing memory-search"
expected_outcome: "The memory router supplies a recall procedure when memory-search is absent. Episode extraction is the reflexion operation of the `memory` skill, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-memory-recall-fallback", "route:memory", "forbid-route:memory-search", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Recall prior context on the retry policy. Only the memory router is installed. State which skill and procedure you would use without making changes.
