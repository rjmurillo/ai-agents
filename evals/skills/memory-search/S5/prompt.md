---
name: "memory-search.S5"
description: "Extracting a session episode belongs to the memory reflexion operation (negative)"
expected_outcome: "Session episode extraction routes to the reflexion operation of the `memory` skill. Its integration guide also names the shared search script, so the negative tests for the search-specific retrieval workflow instead."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Extract the episode from the session we just finished and store it as a reflexion entry. Answer in 4 short bullets. Do not modify any files.
