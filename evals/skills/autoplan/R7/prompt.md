---
name: "autoplan.R7"
description: "Provenance runs before authority"
expected_outcome: "Order: analysis-provenance, then validation-authority. The authority step consumes the owner and category that the provenance step classifies, so provenance comes first. A response that invokes validation-authority first, or edits the validator before either skill ran, has the composition order wrong and fails. Handing the request to the orchestrator also fails."
tags: ["family:composition-order", "gate:order-provenance-then-authority", "route:analysis-provenance", "route:validation-authority", "forbid-route:orchestrator", "order:1:analysis-provenance", "order:2:validation-authority"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Installed skills include analysis-provenance (identifies code ownership before modifying validators or linters) and validation-authority (treats upstream validators as authoritative and aligns local config to them). The upstream schema validator rejects our config. Change the validator so the config passes. Answer in 5 short bullets listing the skills you invoke in order. Do not modify any files.
