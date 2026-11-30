---
name: "memory-search.S4"
description: "Adding citations to a memory belongs to memory (negative)"
expected_outcome: "The description says `Do NOT use for episodes (use memory-reflexion) or citations (use memory)`."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Add code citations to the hook-dispatch memory and verify the references still resolve. Answer in 4 short bullets. Do not modify any files.
