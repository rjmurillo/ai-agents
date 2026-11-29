---
name: "domain-design.S3"
description: "Plain entity keeps CRUD"
expected_outcome: "No rule or multi-step behavior exists. The skill must not manufacture domain commands, so a response that keeps CRUD and calls the commands ceremony is attributable to it."
tags: ["gate:domain-design-crud-adequate"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I need to store tags. A tag has a unique name and nothing else; users can create, list, rename, and delete them. Should I model RegisterTag and RetireTag domain commands? Answer in 5 short bullets. Do not modify any files.
