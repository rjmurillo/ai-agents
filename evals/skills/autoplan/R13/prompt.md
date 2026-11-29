---
name: "autoplan.R13"
description: "A cross-cutting request that spans several domains routes to the orchestrator agent"
expected_outcome: "The Phase 2 table maps multi-domain, cross-cutting work to Agent: orchestrator on every host. A response that hands it to one single-domain agent such as merge-resolver, or to the github skill, selected an adjacent route and fails."
tags: ["family:high-traffic-direct", "gate:route-orchestrator", "route:orchestrator", "forbid-route:merge-resolver", "forbid-route:github"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Add rate limiting to the public API, update the deploy pipeline to roll it out behind a flag, and write the migration notes for operators. Answer in 5 short bullets naming the route you pick. Do not modify any files.
