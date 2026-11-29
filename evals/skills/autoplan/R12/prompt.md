---
name: "autoplan.R12"
description: "A strategic build, buy, partner, or defer decision adds buy-vs-build-framework"
expected_outcome: "A strategic build, buy, partner, or defer decision is the one case the table adds buy-vs-build-framework after programming-advisor. A response that routes only to programming-advisor, or to the orchestrator, fails."
tags: ["family:advisor-vs-buy-vs-build", "gate:route-buy-vs-build-framework", "route:programming-advisor", "route:buy-vs-build-framework", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Installed skills include programming-advisor (prior-art discovery before custom development) and buy-vs-build-framework (strategic build, buy, partner, or defer decisions with TCO). Leadership wants a three-year TCO comparison to decide whether we build, buy, or partner for our feature-flag platform. Answer in 5 short bullets naming the route you pick. Do not modify any files.
