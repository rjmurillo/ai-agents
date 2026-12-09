---
name: "autoplan.R20"
description: "Resuming an approved plan file routes to the plan skill's planner workflow"
expected_outcome: "The plan skill runs its planner workflow mode, which reconciles the plan file against completed work before it continues. The planner skill folded into plan (ADR-131 Amendment 2026-12-08), one skill needs no orchestrator, and the planner executor drives the milestones, so the build skill is not the route."
tags: ["family:lifecycle", "gate:route-plan-file-execution", "route:plan", "forbid-route:orchestrator", "forbid-route:build"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
Resume execution of the approved plan file at plans/payments.md; the last session stopped after milestone 2. State which skill and procedure you would use without making changes.
