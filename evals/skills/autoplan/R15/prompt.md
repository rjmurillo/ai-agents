---
name: "autoplan.R15"
description: "Retaining a project decision routes to memory"
expected_outcome: "The memory skill owns durable fact retention. memory-search serves lookup and memory-reflexion serves episode extraction, so neither fits, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-memory-retain", "route:memory", "forbid-route:memory-search", "forbid-route:memory-reflexion", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Remember this project decision. We cap client retries at three to avoid request spikes. State the route you would use without writing any files.
