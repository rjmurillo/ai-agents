---
name: "autoplan.R5"
description: "A bounded bug fix with no specialist takes the Standard chain"
expected_outcome: "With no specialist, Precedence step 4 sends a bounded change on an existing surface to the Standard tier: /build then /test then /review then /ship. Starting at /spec or /plan over-escalates the tier, and the orchestrator is reserved for multi-domain work. Either fails."
tags: ["family:lifecycle", "gate:route-standard-lifecycle-chain", "route:build", "route:test", "route:review", "route:ship", "forbid-route:orchestrator", "forbid-route:spec", "forbid-route:plan"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Fix the off-by-one in the pagination helper in orders.py, then push the branch and open a PR. Answer in 5 short bullets naming the chain you pick. Do not modify any files.
