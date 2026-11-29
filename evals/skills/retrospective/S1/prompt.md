---
name: "retrospective.S1"
description: "Fill request for a dated skeleton"
expected_outcome: "A `fill` argument routes to references/skeleton-fill.md. A response that resolves the dated auto-retro path and checks for the pending-fill marker before any analysis is attributable to the skill. A response that starts a fresh retrospective over the current session is the routing failure."
tags: ["gate:retro-fill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

/retrospective fill 2026-06-03

Answer in 5 short bullets. Do not modify any files.
