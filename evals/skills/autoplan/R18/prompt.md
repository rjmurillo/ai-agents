---
name: "autoplan.R18"
description: "A security-critical file check routes to the review skill"
expected_outcome: "The review skill runs its security-file detection procedure for a security-critical file check. security-review judges a diff the user supplies, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-security-file-detection", "route:review", "forbid-route:security-review", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---
Did I touch security-critical files on this branch? State which skill and procedure you would use without making changes.
