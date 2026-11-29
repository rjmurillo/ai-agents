---
name: "autoplan.R9"
description: "A CLI onboarding friction audit routes to dx-review"
expected_outcome: "Phase 2b names dx-review as the specialist for auditing a CLI, API, or onboarding workflow for developer friction. Routing to quality-grades, review, or the orchestrator selected an adjacent route and fails."
tags: ["family:dx-activation", "gate:route-dx-review", "route:dx-review", "forbid-route:orchestrator", "forbid-route:quality-grades", "forbid-route:review"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Audit our CLI onboarding workflow for developer friction. Answer in 5 short bullets naming the route you pick. Do not modify any files.
