---
name: "autoplan.R15"
description: "Retaining a project decision routes to memory"
expected_outcome: "The memory skill owns durable fact retention through its write procedure, not its search or reflexion operation, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-memory-retain", "route:memory", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Remember this project decision. We cap client retries at three to avoid request spikes. State the route you would use without writing any files.
