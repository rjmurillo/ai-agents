---
name: "autoplan.R19"
description: "A received correction routes to the retrospective skill in reflect mode"
expected_outcome: "A correction the user just gave, with a request to keep the lesson, routes to the retrospective skill, whose reflect mode turns one correction into a confidence-rated lesson. The `memory` skill's reflexion operation extracts whole session episodes, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-correction-reflect-mode", "route:retrospective", "forbid-route:memory", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
No, that is wrong again: you ran the full test suite when I asked for the one failing test. Capture that lesson so it does not repeat. State which skill and procedure you would use without making changes.
