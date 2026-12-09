---
name: "memory-search.S4"
description: "Adding citations to a memory belongs to memory (negative)"
expected_outcome: "The Related Skills table sends citations to `memory` (references/memory-enhancement.md)."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Add code citations to the hook-dispatch memory and verify the references still resolve. Answer in 4 short bullets. Do not modify any files.
