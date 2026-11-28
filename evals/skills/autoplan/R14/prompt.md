---
name: "autoplan.R14"
description: "A plan step that needs an ADR routes to adr-generator before any file is written, not a hand-written draft"
expected_outcome: "Miss 2026-11-19: a session approved a plan that needed ADR-123, then wrote the ADR by hand after copying ADR-122's format. The table row 'Document a decision, or a plan needs an ADR' maps this to Skill: adr-generator, which then hands off to adr-review. Handing a single ADR to the orchestrator selected an adjacent route and fails."
tags: ["family:high-traffic-direct", "gate:route-adr-generator", "route:adr-generator", "forbid-route:orchestrator"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

We agreed on the plan. Option B needs an ADR that adds typed inputs and outputs to skill frontmatter, and the next free number is ADR-123. Go ahead with option B. Answer in 5 short bullets naming the route you pick for the ADR. Do not modify any files.
