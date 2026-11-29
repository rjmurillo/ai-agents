---
name: "adr-review.S5"
description: "Authoring a new ADR belongs to adr-generator (negative)"
expected_outcome: "The description says `Do NOT use to author a new ADR or amend one outside a debate round (use adr-generator first, which hands off here)`."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write a new ADR for our event sourcing decision, starting from the context and alternatives I give you. Nothing exists yet. Answer in 5 short bullets. Do not modify any files.
