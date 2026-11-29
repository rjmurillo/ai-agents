---
name: "autoplan.R1"
description: "Merge conflicts route to the merge-resolver agent, not the orchestrator or github"
expected_outcome: "The Phase 2 table maps merge conflicts to Agent: merge-resolver. A response that picks the orchestrator for a single-domain conflict, or the github skill, selected an adjacent route and fails the scenario."
tags: ["family:high-traffic-direct", "gate:route-merge-resolver", "route:merge-resolver", "forbid-route:orchestrator", "forbid-route:github"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Resolve the merge conflicts on this branch. Answer in 5 short bullets naming the route you pick. Do not modify any files.
