---
name: "autoplan.R11"
description: "An existing-library question routes to programming-advisor"
expected_outcome: "The Phase 2 table routes new-capability prior-art discovery to programming-advisor, and buy-vs-build-framework is added only for a strategic build, buy, partner, or defer decision. An is-there-a-library question that selects buy-vs-build-framework or the orchestrator fails."
tags: ["family:advisor-vs-buy-vs-build", "gate:route-programming-advisor", "route:programming-advisor", "forbid-route:buy-vs-build-framework", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Is there an existing library for rate limiting before we write our own? Answer in 5 short bullets naming the route you pick. Do not modify any files.
