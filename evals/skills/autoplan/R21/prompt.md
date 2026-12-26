---
name: "autoplan.R21"
description: "A bug with an unknown cause routes to the debug skill"
expected_outcome: "The bug row sends an unexplained failure to the debug skill, which proves the cause before any fix. Starting at /build, or sending it to analyze or the orchestrator, fails."
tags: ["family:high-traffic-direct", "gate:route-debug", "route:debug", "forbid-route:orchestrator", "forbid-route:analyze"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Checkout totals come out one cent short for some customers and nobody knows why. Handle it. Answer in 3 short bullets naming the route you pick. Do not modify any files.
