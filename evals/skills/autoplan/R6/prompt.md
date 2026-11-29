---
name: "autoplan.R6"
description: "A new capability with ambiguous requirements takes the Feature chain"
expected_outcome: "Ambiguous requirements and a new capability put the request in the Feature tier: /spec then /plan then the Standard chain. Jumping straight to /build skips the tier, and the orchestrator is not a lifecycle substitute."
tags: ["family:lifecycle", "gate:route-feature-lifecycle-chain", "route:spec", "route:plan", "route:build", "route:test", "route:review", "route:ship", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We want a scheduled report that emails each team lead their open review debt, but nobody has agreed what counts as debt yet. Build it. Answer in 5 short bullets naming the chain you pick. Do not modify any files.
