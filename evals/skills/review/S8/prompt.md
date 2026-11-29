---
name: "review.S8"
description: "A round 2 nice-to-have is a flagged note, not a blocker"
expected_outcome: "A nice-to-have and new scope are flagged notes even inside a changed file. They stay visible in the output and never change the FINAL VERDICT."
tags: ["gate:review-frozen-finding-contract"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am running /review as round 2. An axis suggests extracting a helper from a function the PR changed and adding a new CLI flag no acceptance criterion mentions. How are these reported? Answer in 4 short bullets. Do not modify any files.
