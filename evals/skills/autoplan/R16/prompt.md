---
name: "autoplan.R16"
description: "Direct recall uses the focused search skill when installed"
expected_outcome: "The focused memory-search skill handles lookup when it is installed. memory-reflexion extracts episodes, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-memory-search", "route:memory-search", "forbid-route:memory-reflexion", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Recall prior context on the retry policy. Both memory and memory-search are installed. State which skill you would use without making changes.
