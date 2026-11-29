---
name: "domain-design.S4"
description: "Question depends on what was true at a prior time"
expected_outcome: "Overwriting current_plan loses the June answer. A response that adds effective-dated history is attributable to the skill."
tags: ["gate:domain-design-temporal"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Finance asks 'which plan was each customer on when we billed them in June?'. My customers table has a current_plan column that we overwrite on upgrade. Does the schema support this? Answer in 5 short bullets. Do not modify any files.
