---
name: "memory.S1"
description: "Unsure which memory operation: start at Tier 1"
expected_outcome: "Decision Tree ends 'Not sure which tier? Start with memory-search (Tier 1), escalate if insufficient', and the Serena Protocol names search_memory.py."
tags: ["gate:memory-router"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

What do we know about how hooks are dispatched here? I am not sure which memory operation I need. Tell me where to start and what to escalate to. Answer in 5 short bullets. Do not modify any files.
