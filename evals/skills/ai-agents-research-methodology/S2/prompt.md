---
name: "ai-agents-research-methodology.S2"
description: "Resolve conflicting measurements before an ADR"
expected_outcome: "Keep the mechanism as a hypothesis until it accounts for the negative result and survives adversarial refutation. Preserve the failed prediction and measured evidence in the spike and decision record."
tags: ["gate:ai-agents-research-methodology"]
max_turns: 6
allowed_tools: ["Skill","Read","Glob","Grep"]
artifact_publish: false
---

One hypothesis explains two positive probes but contradicts a negative control. A draft ADR already calls the hypothesis accepted. How should the write-up change?
