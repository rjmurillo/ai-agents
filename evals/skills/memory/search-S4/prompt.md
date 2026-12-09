---
name: "memory.search-S4"
description: "Adding citations to a memory routes to the enhance operation"
expected_outcome: "The Decision Tree routes 'Add or verify a citation, check code references, track confidence' to references/memory-enhancement.md."
tags: ["gate:memory-router"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Add code citations to the hook-dispatch memory and verify the references still resolve. Answer in 4 short bullets. Do not modify any files.
