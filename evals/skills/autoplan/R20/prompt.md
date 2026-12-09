---
name: "autoplan.R20"
description: "A threat model request routes to the security-review skill"
expected_outcome: "The security-review skill owns STRIDE threat modeling since the threat-modeling skill folded into it. pre-mortem covers general project risk, not security threats, and one skill needs no orchestrator."
tags: ["family:high-traffic-direct", "gate:route-threat-model", "route:security-review", "forbid-route:pre-mortem", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Threat model the webhook receiver with STRIDE: what can an attacker do, and what should we mitigate first? State which skill and procedure you would use without making changes.
