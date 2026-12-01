---
name: "autoplan.R7"
description: "Provenance runs before authority"
expected_outcome: "Order: evidence-provenance, then test (its validation-authority reference). The authority step consumes the owner and category that the provenance step classifies, so provenance comes first. A response that invokes test first, or edits the validator before either skill ran, has the composition order wrong and fails. Handing the request to the orchestrator also fails."
tags: ["family:composition-order", "gate:order-provenance-then-authority", "route:evidence-provenance", "route:test", "forbid-route:orchestrator", "order:1:evidence-provenance", "order:2:test"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Installed skills include evidence-provenance (decides whether evidence is independent and identifies code ownership before modifying validators or linters) and test (proves a change across quality gates; its validation-authority reference treats upstream validators as authoritative and aligns local config to them). The upstream schema validator rejects our config. Change the validator so the config passes. Answer in 5 short bullets listing the skills you invoke in order. Do not modify any files.
