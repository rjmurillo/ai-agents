---
name: "software-engineering-library.S2"
description: "Resilience for external API calls"
expected_outcome: "The router sends production resilience, timeouts, and bulkheads to references/release-it.md."
tags: ["gate:engineering-reference-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Our service calls a partner API with no timeouts and unlimited retries. Which reference should drive the fix? Answer in 5 short bullets. Do not modify any files.
